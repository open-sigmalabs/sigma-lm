"""Section « Tor » des reglages : un interrupteur et l'etat de la connexion."""

import langue
import routeur_tor
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QCheckBox, QLabel
from theme import c

ETATS = {
    "absent": ("#d93025", "tor.exe absent du dossier tor/"),
    "arrete": ("#80868b", "Désactivé"),
    "connexion": ("#e8a100", "Connexion au réseau Tor…"),
    "pret": ("#1e8e3e", "Connecté : OVHcloud ne voit pas ton adresse IP"),
}


def ajouter_bloc(dialogue, page):
    fen = dialogue.fen
    bloc = dialogue._bloc(page, "Tor — cacher ton adresse IP à OVHcloud")
    case = QCheckBox("Passer par Tor pour les modèles gratuits OVHcloud")
    case.setChecked(fen.tor_coche())
    bloc.addWidget(case)
    etat = QLabel()
    bloc.addWidget(etat)
    aide = QLabel(
        "Plus lent. Chaque question passe par un nouveau circuit. Kilo est alors coupé, et rien n'est envoyé si Tor n'est pas connecté. "
        "Les limites d'OVHcloud restent les mêmes. Sans effet avec une clé NVIDIA."
    )
    aide.setWordWrap(True)
    aide.setStyleSheet(c("color: #686b6e; font-size: 12px;"))
    bloc.addWidget(aide)

    def rafraichir():
        nom, avancement = routeur_tor.etat()
        if not case.isChecked() and nom != "absent":
            nom = "arrete"
        couleur, texte = ETATS[nom]
        suite = f" {avancement} %" if nom == "connexion" else ""
        etat.setText(f"<span style='color:{couleur}'>●</span>&nbsp; {langue.t(texte)}{suite}")

    def basculer(actif):
        fen.reglages.setValue("tor_ovh", bool(actif))
        routeur_tor.demarrer() if actif else routeur_tor.arreter()
        rafraichir()

    case.toggled.connect(basculer)
    minuteur = QTimer(etat, interval=1000, timeout=rafraichir)
    minuteur.start()
    rafraichir()
