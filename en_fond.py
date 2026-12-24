"""Appels lents (reseau) hors du fil de la fenetre."""

from __future__ import annotations
import journal

import threading

from PySide6.QtCore import QEventLoop, QObject, QTimer


def lancer(fonction, rappel, parent: QObject | None = None) -> QTimer:
    """Execute `fonction` dans un fil ; `rappel(resultat, erreur)` revient dans l'interface."""
    boite: list = []

    def travail():
        try:
            boite.append((fonction(), None))
        except Exception as exc:
            boite.append((None, exc))

    fil = threading.Thread(target=travail, daemon=True)
    guetteur = QTimer(parent, interval=40)

    def verifier():
        if boite:
            guetteur.stop()
            # Pas de deleteLater : si le parent est detruit avant le traitement
            # de l'evenement differe, Qt plante au prochain event loop.
            rappel(*boite[0])

    guetteur.timeout.connect(verifier)
    fil.start()
    guetteur.start()
    return guetteur


class Attente:
    """Attend un resultat sans figer la fenetre, et se laisse interrompre."""

    def __init__(self):
        self._boucle: QEventLoop | None = None
        self._annule = False

    @property
    def en_cours(self) -> bool:
        return self._boucle is not None

    def annuler(self):
        if self._boucle:
            self._annule = True
            self._boucle.quit()

    def attendre(self, fonction, delai: float, sur_attente=None):
        """Rend (etat, resultat) ; etat vaut ok, trop_long, annule ou panne."""
        if self._boucle:
            return "panne", None
        boite: list = []
        pret = threading.Event()

        def travail():
            try:
                boite.append(fonction())
            except Exception as exc:
                journal.exception("en_fond_travail", exc)
            finally:
                pret.set()

        threading.Thread(target=travail, daemon=True).start()
        self._annule = False
        if not pret.wait(0.05):
            if sur_attente:
                sur_attente()
            boucle = self._boucle = QEventLoop()
            guetteur = QTimer(interval=40)
            guetteur.timeout.connect(lambda: pret.is_set() and boucle.quit())
            guetteur.start()
            QTimer.singleShot(int(delai * 1000), boucle.quit)
            boucle.exec()
            guetteur.stop()
            self._boucle = None
        if self._annule:
            return "annule", None
        if not pret.is_set():
            return "trop_long", None
        return ("ok", boite[0]) if boite else ("panne", None)
