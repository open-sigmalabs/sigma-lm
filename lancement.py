"""Demarrage de l'application : instance unique, icone systeme, controles en arriere-plan."""

import sys
from pathlib import Path

import audit_reseau
import demarrage
import journal
import memoire_obsidian
import packs
import routeur_nim
import routeur_tor
import serveur_local
from config import VERSION
from interface import DOSSIER, Raccourci
from PySide6.QtCore import QSettings, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QSystemTrayIcon
from sigma_demande import charger_police


def lancer(classe_fenetre):
    """Cree la fenetre et fait tourner l'application jusqu'a sa fermeture."""
    journal.installer()
    journal.evenement("demarrage", version=VERSION)
    audit_reseau.activer()
    app = QApplication(sys.argv)

    # une seule fenetre : relancer le raccourci la remet au premier plan
    nom = "sigma-barre-" + Path.home().name
    client = QLocalSocket()
    client.connectToServer(nom)
    if client.waitForConnected(200):
        sys.exit(0)
    QLocalServer.removeServer(nom)
    serveur = QLocalServer()
    serveur.listen(nom)

    if packs.hors_ligne_installe():
        serveur_local.demarrer_en_fond()

    charger_police(app)
    app.setWindowIcon(QIcon(str(DOSSIER / "logo.ico")))
    quota_global = routeur_nim.quota_defaut()
    try:  # migration douce depuis Gemma 5.x / Sigma 0.0.1 (0.0.4), une seule fois
        import migration

        _sig = QSettings("Sigma", "barre")
        _copiees = migration.migrer_reglages(_sig, QSettings("Gemma", "barre"))
        migration.migrer_quota()
        if _copiees:
            from chemins import DOSSIER_APP

            migration.migrer_memoire(
                memoire_obsidian.VAULT, DOSSIER_APP / ".sauvegarde" / "migration.txt"
            )
    except Exception as exc:
        journal.exception("migration", exc)
    fenetre = classe_fenetre(quota=quota_global)
    fenetre._installation_avant = fenetre.installation_existante()
    serveur.newConnection.connect(fenetre.montrer)

    controles = demarrage.Diagnostics(quota=quota_global)
    controles.termine.connect(fenetre.recevoir_diagnostics)

    def apres_animation():
        fenetre.demarrer_apres_animation()
        QTimer.singleShot(0, fenetre.verifier_accueil)
        # les controles (et SymPy) une fois la barre affichee : rien ne saccade
        QTimer.singleShot(300, controles.lancer)
        if fenetre.tor_coche():
            QTimer.singleShot(600, routeur_tor.demarrer)

    if "--no-splash" in sys.argv:
        apres_animation()
    else:
        ecran_demarrage = demarrage.EcranDemarrage()
        ecran_demarrage.termine.connect(apres_animation)
        ecran_demarrage.lancer()

    icone = QSystemTrayIcon(QIcon(str(DOSSIER / "logo.ico")), app)
    icone.setToolTip("Sigma (Ctrl+Alt+G)")

    def clic(raison):
        if raison == QSystemTrayIcon.Trigger:
            fenetre.montrer()
        elif raison == QSystemTrayIcon.Context:
            fenetre.ouvrir_menu()

    icone.activated.connect(clic)
    icone.show()
    QTimer.singleShot(5000, fenetre.verifier_maj_auto)
    QTimer.singleShot(1500, fenetre.afficher_avis_modes)
    raccourci = Raccourci(fenetre.basculer)
    app.installNativeEventFilter(raccourci)
    sys.exit(app.exec())
