"""Etat du quota et de l'acces en ligne."""

import en_fond
import journal
import langue
import messages_erreur
import reseau
import routeur_nim
from PySide6.QtCore import (
    Qt,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QVBoxLayout,
)
from config import (
    VERSION,
)
from dialogue_base import (
    _DialogueCarte,
    _STYLE_STATUT,
)
from interface import (
    MARGE,
)
from widgets_ui import (
    Jauge,
)


class DialogueStatut(_DialogueCarte):
    """Quota et statut NVIDIA : jauge de debit, compteur du jour, API et modeles."""

    def __init__(self, fen):
        super().__init__(fen)
        self.fen = fen
        self._etat = None
        self.setWindowTitle(f"Sigma {VERSION} — Quota et statut NVIDIA")
        self.setStyleSheet(_STYLE_STATUT)
        self.resize(600, 640)
        racine = QVBoxLayout(self)
        racine.setContentsMargins(MARGE + 24, MARGE + 24, MARGE + 24, MARGE + 24)
        racine.setSpacing(16)
        self._entete(racine, "Quota et statut NVIDIA")

        # 1. La question principale : combien d'appels reste-t-il maintenant ?
        minute = self._carte(racine)
        ligne = self._ligne(minute, "Débit par minute")
        self.dispo_minute = self._etiquette("—", "pastille_info")
        ligne.addWidget(self.dispo_minute)
        self.barre_minute = Jauge()
        minute.addWidget(self.barre_minute)
        self.valeur_minute = QLabel("—", self)
        self.valeur_minute.hide()
        self.sous_minute = QLabel("requêtes restantes", self)
        self.sous_minute.hide()

        self.alerte = self._etiquette("", "alerte")
        self.alerte.setWordWrap(True)
        self.alerte.hide()
        racine.addWidget(self.alerte)

        # 2. Etat : acces, journee, resilience, en lignes separees par un filet
        etat = self._carte(racine)
        ligne = self._ligne(etat, "API NVIDIA")
        self.pastille = self._etiquette("Vérification…", "pastille_attente")
        ligne.addWidget(self.pastille)
        self.icone_acces = QLabel("•", self)  # l'etat est deja dit par la pastille
        self.icone_acces.hide()
        self.texte_acces = self._etiquette(
            "Test de la clé API et de l'accès NVIDIA en cours…", "sous"
        )
        self.texte_acces.setWordWrap(True)
        self.texte_acces.setTextInteractionFlags(Qt.TextSelectableByMouse)
        etat.addWidget(self.texte_acces)
        self.label_verif = self._etiquette("", "sous")
        etat.addWidget(self.label_verif)
        etat.addWidget(self._filet())

        ligne = self._ligne(etat, "Aujourd'hui (heure du Pacifique)")
        self.valeur_jour = self._etiquette("—", "modele_nom")
        ligne.addWidget(self.valeur_jour)
        self.texte_jour = self._etiquette("appels effectués", "sous")
        ligne.addWidget(self.texte_jour)
        self.sous_jour = self._etiquette("", "sous")
        etat.addWidget(self.sous_jour)
        self.barre_jour = QProgressBar()
        self.barre_jour.setTextVisible(False)
        self.barre_jour.setRange(0, 100)
        self.barre_jour.setValue(0)
        etat.addWidget(self.barre_jour)
        etat.addWidget(self._filet())

        ligne = self._ligne(etat, "Mode dégradé et résilience")
        self.pastille_resilience = self._etiquette("—", "pastille_attente")
        ligne.addWidget(self.pastille_resilience)
        self.texte_resilience = self._etiquette("—", "sous")
        self.texte_resilience.setWordWrap(True)
        etat.addWidget(self.texte_resilience)
        self.label_file_attente = self._etiquette("File d'attente locale : —", "sous")
        self.label_file_attente.setWordWrap(True)
        etat.addWidget(self.label_file_attente)

        # 3. Modeles en ligne : une ligne par modele
        racine.addWidget(self._etiquette("Modèles en ligne", "section"))
        modeles = self._carte(racine)
        for categorie in ("profond", "generaliste", "rapide"):
            rangee = QHBoxLayout()
            rangee.setSpacing(12)
            rangee.addWidget(
                self._etiquette(routeur_nim.NOMS_COURTS.get(categorie, categorie), "modele_nom")
            )
            rangee.addStretch(1)
            rangee.addWidget(self._etiquette(routeur_nim.modele_pour(categorie), "modele_id"))
            modeles.addLayout(rangee)

        racine.addStretch(1)
        pied = QHBoxLayout()
        self.btn_actualiser = self._bouton("Actualiser", "secondaire")
        self.btn_actualiser.clicked.connect(self._charger)
        self.btn_vider_file = self._bouton("Vider la file", "secondaire")
        self.btn_vider_file.clicked.connect(self._vider_file)
        self.btn_fermer = self._bouton("Fermer", "primaire")
        self.btn_fermer.clicked.connect(self.accept)
        pied.addWidget(self.btn_actualiser)
        pied.addWidget(self.btn_vider_file)
        pied.addStretch(1)
        pied.addWidget(self.btn_fermer)
        racine.addLayout(pied)

    @staticmethod
    def _etiquette(texte, nom):
        etiquette = QLabel(texte)
        etiquette.setObjectName(nom)
        return etiquette

    @staticmethod
    def _carte(racine):
        carte = QFrame()
        carte.setObjectName("carte")
        dedans = QVBoxLayout(carte)
        dedans.setContentsMargins(16, 16, 16, 16)
        dedans.setSpacing(8)
        racine.addWidget(carte)
        return dedans

    def _ligne(self, carte, titre):
        """Titre a gauche ; ce que l'appelant ajoute se place a droite."""
        ligne = QHBoxLayout()
        ligne.setSpacing(8)
        ligne.addWidget(self._etiquette(titre, "carte_titre"))
        ligne.addStretch(1)
        carte.addLayout(ligne)
        return ligne

    @staticmethod
    def _filet():
        filet = QFrame()
        filet.setObjectName("filet")
        filet.setFixedHeight(1)
        return filet

    def _ajuster_hauteur(self):
        """Un message long s'affiche en entier : la fenetre grandit au lieu de le rogner."""
        for texte in (self.texte_acces, self.texte_resilience, self.label_file_attente):
            largeur = self.width() - 2 * (MARGE + 24) - 32
            texte.setMinimumHeight(texte.heightForWidth(largeur))
        self.layout().activate()
        voulue = self.layout().minimumSize().height()
        if voulue > self.height():
            self.resize(self.width(), voulue)

    @staticmethod
    def _appliquer(widget, nom):
        widget.setObjectName(nom)
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.update()

    @staticmethod
    def _regler_barre(barre, restant, limite):
        if isinstance(barre, Jauge):
            part = (restant / limite) if limite else 0
            barre.regler(f"{restant} / {limite}", langue.t("requêtes restantes"), part)
            return
        if limite >= 10**8:
            barre.hide()
            return
        barre.setRange(0, max(1, int(limite)))
        barre.setValue(max(0, min(int(limite), int(restant))))
        part = restant / limite if limite else 0
        nom = "bas" if restant <= 0 else ("moyen" if part <= 0.25 else "")
        DialogueStatut._appliquer(barre, nom)

    def showEvent(self, e):
        super().showEvent(e)
        self._charger()

    def _afficher_resilience(self):
        etat = reseau.etat_resilience()
        degrade = bool(etat["mode_degrade"])
        self._appliquer(self.pastille_resilience, "pastille_ko" if degrade else "pastille_ok")
        if etat["reseau_coupe"]:
            texte = "Hors ligne"
        elif etat["circuit_ouvert"]:
            texte = "API dégradée"
        else:
            texte = "Service normal"
        self.pastille_resilience.setText(texte)
        self.texte_resilience.setText(reseau.resume_resilience())
        self.texte_resilience.setVisible(degrade)  # en temps normal, la pastille suffit
        self.label_file_attente.setText(
            f"File d'attente locale : {etat['file_attente']} demande(s) en attente · "
            "secours serveur_local prêt"
            if degrade
            else f"File d'attente locale : {etat['file_attente']} demande(s) en attente"
        )
        if etat["erreur_file"]:
            self.label_file_attente.setText(
                f"{self.label_file_attente.text()}\n⚠ {etat['erreur_file']}"
            )
        if hasattr(self, "btn_vider_file"):
            self.btn_vider_file.setEnabled(bool(etat["file_attente"]))

    def _vider_file(self):
        try:
            reseau.FILE_ATTENTE.vider()
        except Exception as exc:
            journal.exception("statut_vider_file", exc)
        self._afficher_resilience()

    def _charger(self):
        etat = self.fen.quota_nim.etat()
        self._etat = etat
        self._afficher_etat(etat)
        self._afficher_resilience()
        self._appliquer(self.pastille, "pastille_attente")
        self.pastille.setText("Vérification…")
        self._appliquer(self.icone_acces, "acces_attente")
        self.icone_acces.setText("•")
        self.texte_acces.setText("Test de la clé API et de l'accès NVIDIA en cours…")
        self.label_verif.setText("Dernière vérification : en cours…")
        cle = self.fen.cle_nim()

        def fini(resultat, erreur):
            if erreur is not None:
                self._afficher_acces(False, messages_erreur.lisible(erreur))
            else:
                ok, message = resultat
                self._afficher_acces(bool(ok), str(message))

        en_fond.lancer(lambda: routeur_nim.tester_disponibilite_nim(cle), fini, self)

    def _afficher_etat(self, etat):
        self.valeur_minute.setText(f"{etat.rpm_restant} / {etat.rpm_limite}")
        part = (etat.rpm_restant / etat.rpm_limite) if etat.rpm_limite else 0
        self.barre_minute.regler(self.valeur_minute.text(), langue.t("requêtes restantes"), part)
        pourcentage = int(round(part * 100))
        self.dispo_minute.setText(f"✓  {pourcentage}% " + langue.t("disponible"))
        if etat.rpd_limite >= 10**8:
            self.valeur_jour.setText(str(etat.rpd_utilise))
            self.texte_jour.setText("appels effectués")
            self.sous_jour.setText("∞  " + langue.t("Plafond journalier illimité"))
        else:
            self.valeur_jour.setText(f"{etat.rpd_restant} / {etat.rpd_limite}")
            self.texte_jour.setText("appels restants aujourd'hui")
            self.sous_jour.setText("appels restants aujourd'hui")
        self._regler_barre(self.barre_jour, etat.rpd_restant, etat.rpd_limite)
        if etat.raison_blocage:
            self.alerte.setText(etat.raison_blocage)
            self.alerte.show()
        else:
            self.alerte.hide()
        langue.traduire_interface(self)

    def _afficher_acces(self, ok, message):
        self._appliquer(self.pastille, "pastille_ok" if ok else "pastille_ko")
        self.pastille.setText("Accès OK" if ok else "Indisponible")
        self._appliquer(self.icone_acces, "acces_ok" if ok else "acces_ko")
        self.icone_acces.setText("✓" if ok else "✕")
        self.texte_acces.setText(message)
        self.label_verif.setText("Dernière vérification : à l'instant")
        self._afficher_resilience()
        langue.traduire_interface(self)
        self._ajuster_hauteur()
