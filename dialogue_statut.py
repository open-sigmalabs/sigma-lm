"""Etat du quota et de l'acces en ligne."""

import en_fond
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
    QSizePolicy,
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
        self.resize(760, 690)
        racine = QVBoxLayout(self)
        racine.setContentsMargins(MARGE + 24, MARGE + 16, MARGE + 24, MARGE + 12)
        racine.setSpacing(12)
        self._entete(racine, "Quota et statut NVIDIA")

        # Corps : a gauche le debit par minute, a droite le jour et l'API
        corps = QHBoxLayout()
        corps.setSpacing(12)

        # Debit par minute : jauge circulaire
        carte_minute = QFrame()
        carte_minute.setObjectName("carte")
        gauche = QVBoxLayout(carte_minute)
        gauche.setContentsMargins(18, 16, 18, 16)
        gauche.setSpacing(8)
        titre_minute = QLabel("Débit par minute")
        titre_minute.setObjectName("carte_titre")
        gauche.addWidget(titre_minute)
        gauche.addStretch(1)
        self.barre_minute = Jauge()
        gauche.addWidget(self.barre_minute, 0, Qt.AlignHCenter)
        gauche.addStretch(1)
        self.dispo_minute = QLabel("—")
        self.dispo_minute.setObjectName("pastille_info")
        self.dispo_minute.setAlignment(Qt.AlignCenter)
        gauche.addWidget(self.dispo_minute, 0, Qt.AlignHCenter)
        self.valeur_minute = QLabel("—")
        self.valeur_minute.hide()
        self.sous_minute = QLabel("requêtes restantes")
        self.sous_minute.hide()
        corps.addWidget(carte_minute, 1)

        # Colonne droite : aujourd'hui, puis API NVIDIA
        droite = QVBoxLayout()
        droite.setSpacing(12)

        carte_jour = QFrame()
        carte_jour.setObjectName("carte")
        jour = QVBoxLayout(carte_jour)
        jour.setContentsMargins(18, 16, 18, 16)
        jour.setSpacing(6)
        titre_jour = QLabel("Aujourd'hui (heure du Pacifique)")
        titre_jour.setObjectName("carte_titre")
        jour.addWidget(titre_jour)
        self.valeur_jour = QLabel("—")
        self.valeur_jour.setObjectName("grand")
        jour.addWidget(self.valeur_jour)
        self.texte_jour = QLabel("appels effectués")
        self.texte_jour.setObjectName("sous")
        jour.addWidget(self.texte_jour)
        ligne_jour = QHBoxLayout()
        ligne_jour.setSpacing(8)
        self.sous_jour = QLabel("")
        self.sous_jour.setObjectName("pastille_info")
        self.sous_jour.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
        ligne_jour.addWidget(self.sous_jour)
        self.barre_jour = QProgressBar()
        self.barre_jour.setTextVisible(False)
        self.barre_jour.setRange(0, 100)
        self.barre_jour.setValue(0)
        ligne_jour.addWidget(self.barre_jour, 1)
        jour.addLayout(ligne_jour)
        droite.addWidget(carte_jour)

        carte_api = QFrame()
        carte_api.setObjectName("carte")
        api = QVBoxLayout(carte_api)
        api.setContentsMargins(18, 14, 18, 14)
        api.setSpacing(8)
        ligne_api = QHBoxLayout()
        ligne_api.setSpacing(8)
        titre_api = QLabel("API NVIDIA")
        titre_api.setObjectName("carte_titre")
        ligne_api.addWidget(titre_api)
        ligne_api.addStretch(1)
        self.pastille = QLabel("Vérification…")
        self.pastille.setObjectName("pastille_attente")
        ligne_api.addWidget(self.pastille)
        api.addLayout(ligne_api)
        statut = QHBoxLayout()
        statut.setSpacing(8)
        self.icone_acces = QLabel("•")
        self.icone_acces.setObjectName("acces_attente")
        statut.addWidget(self.icone_acces)
        self.texte_acces = QLabel("Test de la clé API et de l'accès NVIDIA en cours…")
        self.texte_acces.setObjectName("texte_acces")
        self.texte_acces.setWordWrap(True)
        statut.addWidget(self.texte_acces, 1)
        api.addLayout(statut)
        self.label_verif = QLabel("")
        self.label_verif.setObjectName("sous")
        api.addWidget(self.label_verif)
        droite.addWidget(carte_api)

        carte_resilience = QFrame()
        carte_resilience.setObjectName("carte")
        resilience = QVBoxLayout(carte_resilience)
        resilience.setContentsMargins(18, 14, 18, 14)
        resilience.setSpacing(6)
        ligne_resilience = QHBoxLayout()
        ligne_resilience.setSpacing(8)
        titre_resilience = QLabel("Mode dégradé et résilience")
        titre_resilience.setObjectName("carte_titre")
        ligne_resilience.addWidget(titre_resilience)
        ligne_resilience.addStretch(1)
        self.pastille_resilience = QLabel("—")
        self.pastille_resilience.setObjectName("pastille_attente")
        ligne_resilience.addWidget(self.pastille_resilience)
        resilience.addLayout(ligne_resilience)
        self.texte_resilience = QLabel("—")
        self.texte_resilience.setObjectName("sous")
        self.texte_resilience.setWordWrap(True)
        resilience.addWidget(self.texte_resilience)
        self.label_file_attente = QLabel("File d'attente locale : —")
        self.label_file_attente.setObjectName("sous")
        self.label_file_attente.setWordWrap(True)
        resilience.addWidget(self.label_file_attente)
        droite.addWidget(carte_resilience)
        droite.addStretch(1)
        corps.addLayout(droite, 1)
        racine.addLayout(corps, 1)

        self.alerte = QLabel()
        self.alerte.setObjectName("alerte")
        self.alerte.setWordWrap(True)
        self.alerte.hide()
        racine.addWidget(self.alerte)

        # Modeles en ligne : trois petites cartes cote a cote
        titre_modeles = QLabel("Modèles en ligne")
        titre_modeles.setObjectName("section")
        racine.addWidget(titre_modeles)
        rangee = QHBoxLayout()
        rangee.setSpacing(12)
        for categorie in ("profond", "generaliste", "rapide"):
            carte = QFrame()
            carte.setObjectName("carte")
            v = QVBoxLayout(carte)
            v.setContentsMargins(14, 10, 14, 10)
            v.setSpacing(2)
            nom = QLabel(routeur_nim.NOMS_COURTS.get(categorie, categorie))
            nom.setObjectName("modele_nom")
            v.addWidget(nom)
            identifiant = QLabel(routeur_nim.modele_pour(categorie))
            identifiant.setObjectName("modele_id")
            identifiant.setWordWrap(True)
            v.addWidget(identifiant)
            rangee.addWidget(carte, 1)
        racine.addLayout(rangee)

        # Pied : filet fin, Actualiser a gauche, Fermer a droite
        filet = QFrame()
        filet.setObjectName("filet")
        filet.setFixedHeight(1)
        racine.addWidget(filet)
        pied = QHBoxLayout()
        self.btn_actualiser = self._bouton("Actualiser", "secondaire")
        self.btn_actualiser.clicked.connect(self._charger)
        self.btn_fermer = self._bouton("Fermer", "primaire")
        self.btn_fermer.clicked.connect(self.accept)
        pied.addWidget(self.btn_actualiser)
        pied.addStretch(1)
        pied.addWidget(self.btn_fermer)
        racine.addLayout(pied)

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
        self.label_file_attente.setText(
            f"File d'attente locale : {etat['file_attente']} demande(s) en attente · "
            "secours serveur_local prêt"
            if degrade
            else f"File d'attente locale : {etat['file_attente']} demande(s) en attente"
        )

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
