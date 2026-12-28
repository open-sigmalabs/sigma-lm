"""Bloc « Tor » de la page Confidentialite des reglages."""

from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QCheckBox

import tor_sigma

LIBELLE = "Passer par Tor pour le modèle gratuit OVHcloud (IP masquée)"
ASTUCE = (
    "Envoie les demandes OVHcloud par un circuit Tor fixe (tor.exe dans le dossier tor/). "
    "Le quota reste celui de l'adresse de sortie Tor."
)


def ajouter_bloc(dialogue, page):
    """Ajoute le bloc Tor (case a cocher et etat) a la page de reglages."""
    bloc = dialogue._bloc(page, "Confidentialité du réseau (Tor)")
    case = QCheckBox(LIBELLE)
    case.setToolTip(ASTUCE)
    case.setChecked(dialogue.fen.tor_actif())
    bloc.addWidget(case)
    etiquette = dialogue._texte(tor_sigma.texte_etat())
    bloc.addWidget(etiquette)

    def maj():
        texte = tor_sigma.texte_etat()
        if etiquette.text() != texte:
            etiquette.setText(texte)

    case.toggled.connect(lambda actif: (dialogue.fen.basculer_tor(bool(actif)), maj()))
    minuteur = QTimer(dialogue)
    minuteur.setInterval(700)
    minuteur.timeout.connect(maj)
    minuteur.start()
    dialogue.case_tor = case
    dialogue.etat_tor = etiquette
    return bloc
