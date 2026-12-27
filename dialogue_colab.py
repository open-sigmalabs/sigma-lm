"""Fenetre de la session Colab."""

import journal

import colab_sigma
import html
import langue
import queue
import threading
import webbrowser
from PySide6.QtCore import (
    QTimer,
    Qt,
)
from PySide6.QtGui import (
    QColor,
)
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)
from config import (
    VERSION,
)
from dialogue_base import (
    _DialogueCarte,
    _STYLE_COLAB,
)
from interface import (
    MARGE,
)
from theme import (
    c,
)
from widgets_ui import (
    EtapesDemarrage,
    Interrupteur,
)


class DialogueColab(_DialogueCarte):
    """Modele Colab gratuit en trois etapes : compte Google, modele, session."""

    def __init__(self, fen):
        super().__init__(fen)
        self.fen = fen
        self._occupe = False
        self._annule = False
        self._auto_pending = False
        self._attente_code = False
        self._derniere_erreur_oauth = ""
        self._erreur = False
        self.setWindowTitle(f"Sigma {VERSION} — Modèle Colab (gratuit)")
        self.setStyleSheet(_STYLE_COLAB)
        palette = self.palette()
        palette.setColor(palette.ColorRole.Link, QColor(c("#1f4fb4")))
        self.setPalette(palette)
        ecran = QApplication.primaryScreen()
        haut = ecran.availableGeometry().height() if ecran else 900
        self.resize(640, min(780, haut - 40))

        racine = QVBoxLayout(self)
        racine.setContentsMargins(MARGE + 24, MARGE + 24, MARGE + 24, MARGE + 24)
        racine.setSpacing(16)
        entete = QHBoxLayout()
        self._entete(entete, "Modèle Colab (gratuit)")
        self.pastille = QLabel("")
        self.pastille.setObjectName("pastille")
        entete.addWidget(self.pastille, 0, Qt.AlignTop)
        racine.addLayout(entete)

        defilement = QScrollArea()
        defilement.setWidgetResizable(True)
        defilement.setFrameShape(QFrame.NoFrame)
        defilement.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        contenu = QWidget()
        contenu.setObjectName("contenu")
        page = QVBoxLayout(contenu)
        page.setContentsMargins(0, 0, 8, 0)
        page.setSpacing(16)
        defilement.setWidget(contenu)
        self.defilement = defilement
        racine.addWidget(defilement, 1)

        page.addWidget(
            self._aide(
                "Gemma 4 26B tourne sur un GPU T4 gratuit de Google : rien à télécharger sur ce PC. "
                "Il faut Internet. Google limite la durée et le quota des sessions gratuites."
            )
        )

        # 1. Compte Google
        carte, self.num_compte = self._carte(page, "1", "Compte Google")
        self.label_compte = self._aide("")
        carte.addWidget(self.label_compte)
        ligne = QHBoxLayout()
        self.btn_google = self._bouton("Se connecter avec Google", "primaire")
        self.btn_google.clicked.connect(lambda: self._connexion_google(False))
        ligne.addWidget(self.btn_google)
        ligne.addStretch(1)
        carte.addLayout(ligne)
        self.zone_code = QWidget()
        bloc = QVBoxLayout(self.zone_code)
        bloc.setContentsMargins(0, 0, 0, 0)
        saisie = QHBoxLayout()
        self.champ_code = QLineEdit()
        self.champ_code.setPlaceholderText("Colle ici le code affiché par Google")
        self.champ_code.returnPressed.connect(self._valider_code)
        saisie.addWidget(self.champ_code, 1)
        self.btn_code = self._bouton("Valider", "primaire")
        self.btn_code.clicked.connect(self._valider_code)
        saisie.addWidget(self.btn_code)
        bloc.addLayout(saisie)
        self.label_lien = QLabel("")
        self.label_lien.setObjectName("aide")
        self.label_lien.setOpenExternalLinks(True)
        bloc.addWidget(self.label_lien)
        carte.addWidget(self.zone_code)

        # 2. Modele
        carte, self.num_modele = self._carte(page, "2", "Modèle")
        self.combo_modele = QComboBox()
        for cle, infos in colab_sigma.MODELES.items():
            self.combo_modele.addItem(infos["nom"], cle)
        idx = self.combo_modele.findData(colab_sigma.modele_choisi())
        if idx >= 0:
            self.combo_modele.setCurrentIndex(idx)
        self.combo_modele.currentIndexChanged.connect(
            lambda _i: self._choisir_modele(self.combo_modele.currentData())
        )
        carte.addWidget(self.combo_modele)
        self.label_note = self._aide(colab_sigma.MODELES[colab_sigma.modele_choisi()]["note"])
        carte.addWidget(self.label_note)
        ligne = QHBoxLayout()
        ligne.addWidget(
            self._aide(
                "Garder une copie sur mon Google Drive (11 à 14 Go d'espace) "
                "pour redémarrer plus vite"
            ),
            1,
        )
        self.case_drive = Interrupteur()
        self.case_drive.setAccessibleName("Copie sur Google Drive")
        self.case_drive.setChecked(colab_sigma.cache_drive_actif())
        self.case_drive.toggled.connect(self._choisir_cache_drive)
        ligne.addWidget(self.case_drive)
        carte.addLayout(ligne)

        # 3. Session
        carte, self.num_session = self._carte(page, "3", "Session")
        self.label_statut = QLabel("")
        self.label_statut.setObjectName("statut")
        self.label_statut.setWordWrap(True)
        self.label_statut.setTextInteractionFlags(Qt.TextSelectableByMouse)
        carte.addWidget(self.label_statut)
        self.etapes = EtapesDemarrage()
        self.etapes.hide()
        carte.addWidget(self.etapes)
        ligne = QHBoxLayout()
        self.btn_demarrer = self._bouton("Démarrer la session", "primaire")
        self.btn_demarrer.clicked.connect(self._demarrer)
        ligne.addWidget(self.btn_demarrer)
        self.btn_annuler = self._bouton("Annuler", "secondaire")
        self.btn_annuler.clicked.connect(self._annuler)
        ligne.addWidget(self.btn_annuler)
        self.btn_arreter = self._bouton("Arrêter la session", "secondaire")
        self.btn_arreter.clicked.connect(self._arreter)
        ligne.addWidget(self.btn_arreter)
        ligne.addStretch(1)
        carte.addLayout(ligne)
        carte.addWidget(
            self._aide(
                "Messages et réponses chiffrés entre ce PC et la machine Colab. Google héberge "
                "cette machine : le modèle y lit le texte en mémoire, Google pourrait donc "
                "techniquement y accéder. Pour que rien ne sorte du PC, utilise le mode hors-ligne."
            )
        )

        # Reglages avances et journal, replies par defaut
        liens = QHBoxLayout()
        self.btn_avance = self._bouton("Réglages avancés", "texte")
        self.btn_avance.setCheckable(True)
        liens.addWidget(self.btn_avance)
        self.btn_journal = self._bouton("Journal", "texte")
        self.btn_journal.setCheckable(True)
        liens.addWidget(self.btn_journal)
        liens.addStretch(1)
        self.btn_oublier = self._bouton("Oublier le compte", "texte")
        self.btn_oublier.clicked.connect(self._oublier_compte)
        liens.addWidget(self.btn_oublier)
        page.addLayout(liens)

        self.zone_avancee = QFrame()
        self.zone_avancee.setObjectName("carte")
        avance = QVBoxLayout(self.zone_avancee)
        avance.setContentsMargins(16, 16, 16, 16)
        avance.setSpacing(8)
        avance.addWidget(
            self._aide(
                "Sigma crée le projet Google Cloud tout seul. Si Google refuse, "
                '<a href="https://console.cloud.google.com/projectcreate">crée-le</a>, '
                '<a href="https://console.cloud.google.com/apis/api/colaboratory.googleapis.com">'
                "active l'API Colab</a> puis colle son identifiant ici."
            )
        )
        ligne = QHBoxLayout()
        self.champ_projet = QLineEdit(colab_sigma.projet_id())
        self.champ_projet.setPlaceholderText("ID du projet Google Cloud")
        ligne.addWidget(self.champ_projet, 1)
        self.btn_projet = self._bouton("Enregistrer", "secondaire")
        self.btn_projet.clicked.connect(self._enregistrer_projet)
        ligne.addWidget(self.btn_projet)
        avance.addLayout(ligne)
        avance.addWidget(
            self._aide(
                "Connexion refusée ? Utilise ton propre client OAuth de type « Application de bureau » "
                '(<a href="https://console.cloud.google.com/apis/credentials">Identifiants</a>).'
            )
        )
        self.champ_client_id = QLineEdit(
            colab_sigma._client_oauth()[0] if colab_sigma.client_personnel() else ""
        )
        self.champ_client_id.setPlaceholderText("Identifiant client OAuth")
        avance.addWidget(self.champ_client_id)
        ligne = QHBoxLayout()
        self.champ_client_secret = QLineEdit()
        self.champ_client_secret.setEchoMode(QLineEdit.Password)
        self.champ_client_secret.setPlaceholderText("Secret client OAuth")
        ligne.addWidget(self.champ_client_secret, 1)
        self.btn_client = self._bouton("Enregistrer", "secondaire")
        self.btn_client.clicked.connect(self._enregistrer_client)
        ligne.addWidget(self.btn_client)
        avance.addLayout(ligne)
        adresse = self._aide(
            "Client de type « Application Web » : ajoute exactement cette adresse dans "
            "« URI de redirection autorisés »."
        )
        avance.addWidget(adresse)
        self.champ_redirection = QLineEdit(colab_sigma.REDIRECTION_LOCALE)
        self.champ_redirection.setReadOnly(True)
        avance.addWidget(self.champ_redirection)
        self.btn_client_defaut = self._bouton(
            "Revenir au client Google par défaut (rien à configurer)", "secondaire"
        )
        self.btn_client_defaut.setAutoDefault(False)
        self.btn_client_defaut.clicked.connect(self._client_par_defaut)
        avance.addWidget(self.btn_client_defaut)
        page.addWidget(self.zone_avancee)
        self.zone_avancee.hide()
        self.btn_avance.toggled.connect(self.zone_avancee.setVisible)

        self.journal = QPlainTextEdit()
        self.journal.setObjectName("journal")
        self.journal.setReadOnly(True)
        self.journal.setMaximumBlockCount(400)
        self.journal.setMinimumHeight(150)
        self.journal.hide()
        self.btn_journal.toggled.connect(self.journal.setVisible)
        page.addWidget(self.journal)
        page.addStretch(1)

        ligne = QHBoxLayout()
        ligne.addStretch(1)
        bouton = self._bouton("Fermer", "secondaire")
        bouton.clicked.connect(self.accept)
        ligne.addWidget(bouton)
        racine.addLayout(ligne)
        for b in (self.btn_google, self.btn_code, self.btn_projet, self.btn_client):
            b.setAutoDefault(False)

        self.champ_code.textChanged.connect(
            lambda _t: self.btn_code.setEnabled(
                not self._occupe and bool(self.champ_code.text().strip())
            )
        )
        self._file = queue.Queue()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._lire_file)
        self._timer.start(350)
        self._rafraichir()

    # ---- construction
    def _aide(self, texte):
        lien = c("#1f4fb4")
        label = QLabel(texte.replace("<a href=", f'<a style="color:{lien}" href='))
        label.setObjectName("aide")
        label.setWordWrap(True)
        label.setOpenExternalLinks(True)
        return label

    def _carte(self, page, numero, titre):
        cadre = QFrame()
        cadre.setObjectName("carte")
        boite = QVBoxLayout(cadre)
        boite.setContentsMargins(16, 16, 16, 16)
        boite.setSpacing(8)
        entete = QHBoxLayout()
        entete.setSpacing(8)
        pastille = QLabel(numero)
        pastille.setObjectName("numero")
        pastille.setFixedSize(26, 26)
        pastille.setAlignment(Qt.AlignCenter)
        pastille.setProperty("numero", numero)
        entete.addWidget(pastille)
        nom = QLabel(titre)
        nom.setObjectName("carte_titre")
        entete.addWidget(nom)
        entete.addStretch(1)
        boite.addLayout(entete)
        page.addWidget(cadre)
        return boite, pastille

    # ---- etat
    @staticmethod
    def _etat(widget, etat, texte=None):
        if texte is not None:
            widget.setText(langue.t(texte))
        if widget.property("etat") != etat:
            widget.setProperty("etat", etat)
            widget.style().unpolish(widget)
            widget.style().polish(widget)

    def _rafraichir(self):
        connecte = colab_sigma.connecte()
        complet = connecte and colab_sigma.scopes_etendus()
        pret = connecte and colab_sigma.session_prete()
        libre = not self._occupe
        for num, fait, actif in (
            (self.num_compte, complet, not complet),
            (self.num_modele, complet, False),
            (self.num_session, pret, complet and not pret),
        ):
            self._etat(num, "fait" if fait else "actif" if actif else "")
            num.setText("✓" if fait else num.property("numero"))
        if pret:
            self._etat(self.pastille, "fait", "Prêt")
        elif self._occupe:
            self._etat(self.pastille, "actif", "En cours…")
        elif self._erreur:
            self._etat(self.pastille, "erreur", "Échec")
        else:
            self._etat(self.pastille, "", "Arrêté")
        self.label_compte.setText(
            langue.t(
                "Compte connecté."
                if complet
                else "Il manque des autorisations : reconnecte-toi et coche toutes les cases."
                if connecte
                else "Autorise Sigma dans ton navigateur (coche toutes les cases), "
                "puis colle le code affiché."
            )
        )
        self.btn_google.setVisible(not complet)
        self.btn_google.setEnabled(libre)
        self.zone_code.setVisible(self._attente_code)
        self.btn_code.setEnabled(libre and bool(self.champ_code.text().strip()))
        self.btn_oublier.setVisible(connecte)
        self.btn_oublier.setEnabled(libre)
        self.btn_demarrer.setVisible(not pret and not self._occupe)
        self.btn_demarrer.setEnabled(libre and connecte)
        self.btn_annuler.setVisible(self._occupe and self.etapes.en_cours)
        self.btn_annuler.setEnabled(not self._annule)
        self.btn_arreter.setVisible(pret)
        self.btn_arreter.setEnabled(libre)
        for w in (
            self.champ_projet,
            self.btn_projet,
            self.champ_client_id,
            self.champ_client_secret,
            self.btn_client,
        ):
            w.setEnabled(libre)
        self.btn_client_defaut.setVisible(colab_sigma.client_personnel())
        self.btn_client_defaut.setEnabled(libre)
        self.combo_modele.setEnabled(libre and not pret)
        self.case_drive.setEnabled(libre and not pret)
        if not self.label_statut.text() or (pret and libre):
            self._etat(
                self.label_statut,
                "",
                "La session est prête : Sigma répond avec Gemma 4 26B."
                if pret
                else "Connecte ton compte, puis démarre la session."
                if not connecte
                else "Premier démarrage : environ 5 à 10 minutes.",
            )

    def _journal(self, texte, erreur=False):
        texte = str(texte)
        self.journal.appendPlainText(texte)
        self._etat(
            self.label_statut, "erreur" if erreur else "", texte.splitlines()[0] if texte else ""
        )
        if self.etapes.en_cours:
            self.etapes.informer(texte)

    def _lire_file(self):
        if not self._occupe:
            erreur = colab_sigma.erreur_oauth()
            if erreur and erreur != self._derniere_erreur_oauth:
                self._derniere_erreur_oauth = erreur
                self._attente_code = False
                self._erreur = True
                colab_sigma.effacer_code_oauth()
                self._auto_pending = False
                self._journal("Connexion Google impossible : " + erreur, True)
                self._rafraichir()
            else:
                code = colab_sigma.code_oauth()
                if code:
                    self._attente_code = False
                    colab_sigma.effacer_code_oauth()
                    self.champ_code.setText(code)
                    self._valider_code()
        while True:
            try:
                genre, valeur = self._file.get_nowait()
            except queue.Empty:
                break
            if genre == "log":
                self._journal(valeur)
            elif genre == "etape":
                self.etapes.aller(valeur)
            elif genre == "auto":
                self._occupe = False
                self._auto_pending = False
                self._lancer_auto()
            elif genre == "fini":
                ok, message = valeur
                self._occupe = False
                self._erreur = not ok
                self.etapes.terminer(ok)
                self.label_statut.show()
                self.champ_projet.setText(colab_sigma.projet_id())
                self._journal(message, not ok)
                if not ok and "\n" in message:
                    self.btn_journal.setChecked(True)
                self._rafraichir()

    # ---- actions
    def _enregistrer_projet(self):
        colab_sigma.definir_projet(self.champ_projet.text())
        self._journal("Projet Google Cloud enregistré.")
        self._rafraichir()

    def _enregistrer_client(self):
        try:
            colab_sigma.definir_client_oauth(
                self.champ_client_id.text(), self.champ_client_secret.text()
            )
        except Exception as exc:
            self._journal(str(exc), True)
            return
        self.champ_client_secret.setText("")
        if colab_sigma.client_personnel():
            self._journal("Client OAuth personnel enregistré. Reconnecte-toi avec Google.")
        else:
            self._journal("Client OAuth personnel effacé : client Google par défaut utilisé.")
        self._rafraichir()

    def _client_par_defaut(self):
        colab_sigma.arreter_attente_oauth()
        self._attente_code = False
        self.champ_client_id.clear()
        self.champ_client_secret.clear()
        self._enregistrer_client()

    def _choisir_cache_drive(self, actif):
        colab_sigma.definir_cache_drive(bool(actif))

    def _connexion_google(self, auto=False):
        self._auto_pending = bool(auto)
        self._attente_code = True
        self._erreur = False
        self._derniere_erreur_oauth = ""
        try:
            url = colab_sigma.url_connexion()
        except colab_sigma.ColabErreur as exc:
            self._attente_code = False
            self._auto_pending = False
            self._erreur = True
            self._journal(str(exc), True)
            self._rafraichir()
            return
        self.label_lien.setText(
            f'<a style="color:{c("#1f4fb4")}" href="{html.escape(url)}">'
            + langue.t("Rouvrir la page Google")
            + "</a>"
        )
        try:
            webbrowser.open(url)
        except Exception as exc:
            journal.exception("dialogue_colab_navigateur", exc)
        self.champ_code.clear()
        self._journal("Autorise Sigma dans le navigateur, puis colle le code ci-dessus.")
        self._rafraichir()
        self.champ_code.setFocus()

    def _valider_code(self):
        if self._occupe:
            return
        code = self.champ_code.text().strip()
        if not code:
            return
        auto = self._auto_pending
        self._occupe = True
        self._rafraichir()

        def travail():
            try:
                colab_sigma.terminer_connexion(code)
                self._file.put(("log", "Compte Google connecté."))
                self._attente_code = False
                if auto:
                    self._file.put(("auto", None))
                else:
                    self._file.put(("fini", (True, "Compte Google connecté.")))
            except Exception as exc:
                self._attente_code = True
                self._file.put(("fini", (False, f"Connexion impossible : {exc}")))

        threading.Thread(target=travail, daemon=True).start()

    def _demarrer(self):
        if self._occupe:
            return
        if not colab_sigma.connecte() or not colab_sigma.scopes_etendus():
            self._connexion_google(True)
            return
        self._lancer_auto()

    def _lancer_auto(self):
        self._occupe = True
        self._annule = False
        self._erreur = False
        self.label_statut.hide()  # le detail s'affiche sous l'etape en cours
        self.etapes.demarrer()
        self._journal("Préparation…")
        self._rafraichir()
        # jusqu'au bouton Annuler, place sous la liste des etapes
        QTimer.singleShot(60, lambda: self.defilement.ensureWidgetVisible(self.btn_annuler, 0, 16))

        def progres(texte):
            self._file.put(("log", texte))

        def travail():
            try:
                if not colab_sigma.projet_id():
                    colab_sigma.configurer_automatiquement(progression=progres)
                colab_sigma.demarrer(
                    progression=progres,
                    session_attendue=lambda: not self._annule,
                    etape=lambda numero: self._file.put(("etape", numero)),
                )
                self._file.put(
                    ("fini", (True, "Tout est prêt : Sigma répond avec Gemma 4 26B sur Colab."))
                )
            except Exception as exc:
                self._file.put(("fini", (False, f"Échec : {exc}")))

        threading.Thread(target=travail, daemon=True).start()

    def _annuler(self):
        self._annule = True
        self.btn_annuler.setEnabled(False)
        self._journal("Annulation en cours…")

    def _oublier_compte(self):
        colab_sigma.arreter_attente_oauth()
        self._attente_code = False
        colab_sigma.deconnecter()
        self.champ_code.clear()
        self._journal("Compte Google oublié sur ce PC.")
        self._rafraichir()

    def _choisir_modele(self, cle):
        if not cle:
            return
        try:
            colab_sigma.definir_modele(cle)
            self.label_note.setText(langue.t(colab_sigma.MODELES[cle]["note"]))
        except Exception as exc:
            self._journal(str(exc), True)

    def _arreter(self):
        if self._occupe:
            return
        self._occupe = True
        self._rafraichir()

        def travail():
            try:
                libere = colab_sigma.arreter()
            except Exception as exc:
                journal.exception("dialogue_colab_arret", exc)
                libere = False
            message = (
                "Session Colab arrêtée et libérée."
                if libere
                else "Arrêt non confirmé par Google : réessaie, la machine tourne peut-être encore."
            )
            self._file.put(("fini", (libere, message)))

        threading.Thread(target=travail, daemon=True).start()

    @property
    def en_attente(self) -> bool:
        """Un demarrage ou une connexion est en cours : la fenetre doit etre gardee."""
        return self._occupe or self._attente_code

    def showEvent(self, e):
        self._timer.start(350)
        super().showEvent(e)

    def closeEvent(self, e):
        if not self._occupe:
            self._timer.stop()
        super().closeEvent(e)
