"""Calculs mathematiques dans un processus a part.

Certaines integrales prennent des dizaines de secondes : faites dans la fenetre,
elles la figeaient sans recours. Ici le calcul tourne ailleurs, la barre reste
vivante, et on peut l'interrompre (Echap ou delai depasse) en tuant le processus.
"""

from __future__ import annotations
import journal

import json
import sys
from pathlib import Path

from PySide6.QtCore import QEventLoop, QObject, QProcess, QTimer

SCRIPT = Path(__file__).resolve()
DELAI = 15.0  # secondes


class Calculateur(QObject):
    """Un processus de calcul garde pret, relance apres chaque interruption."""

    def __init__(self, parent=None, commande: list[str] | None = None):
        super().__init__(parent)
        if commande is not None:
            self.commande = commande
        elif getattr(sys, "frozen", False):
            # executable PyInstaller : le meme exe relance en mode « serveur de calcul »
            self.commande = [sys.executable, "--calcul-serveur"]
        else:
            self.commande = [sys.executable, str(SCRIPT)]
        self._processus: QProcess | None = None
        self._boucle: QEventLoop | None = None
        self._annule = False

    def demarrer(self) -> bool:
        if self._processus and self._processus.state() != QProcess.NotRunning:
            return True
        processus = QProcess(self)
        processus.setStandardErrorFile(QProcess.nullDevice())
        # Une seule connexion par processus : inutile d'en ajouter a chaque
        # calcul, les boucles d'attente sont detruites apres usage.
        processus.readyReadStandardOutput.connect(self._sur_sortie)
        processus.finished.connect(self._sur_sortie)
        processus.start(self.commande[0], self.commande[1:])
        if not processus.waitForStarted(3000):
            return False
        self._processus = processus
        return True

    def _sur_sortie(self):
        """Reveille la boucle en cours, et elle seule."""
        if self._boucle is not None:
            self._boucle.quit()

    def arreter(self):
        processus, self._processus = self._processus, None
        if processus:
            processus.kill()
            processus.waitForFinished(1000)
            processus.deleteLater()

    @property
    def en_cours(self) -> bool:
        return self._boucle is not None

    def annuler(self):
        """Interrompt le calcul en cours (Echap, nouvelle discussion)."""
        if self._boucle:
            self._annule = True
            self._boucle.quit()

    def calculer(self, question: str, sur_attente=None, delai: float = DELAI):
        """Rend (etat, reponse) ; etat vaut ok, trop_long, annule ou panne.

        La reponse est None quand la question n'est pas un calcul.
        """
        if self._boucle or not self.demarrer():
            return "panne", None
        processus = self._processus
        processus.write((json.dumps(question) + "\n").encode("ascii"))
        self._annule = False
        if not processus.canReadLine():
            processus.waitForReadyRead(150)  # cas courant : reponse immediate
        if not processus.canReadLine() and processus.state() != QProcess.NotRunning:
            if sur_attente:
                sur_attente()
            boucle = self._boucle = QEventLoop()
            minuteur = QTimer(singleShot=True, interval=int(delai * 1000))
            minuteur.timeout.connect(boucle.quit)
            minuteur.start()
            boucle.exec()
            minuteur.stop()
            self._boucle = None

        if not self._annule and processus.canReadLine():
            try:
                return "ok", json.loads(bytes(processus.readLine()).decode("ascii"))
            except (ValueError, UnicodeDecodeError) as exc:
                journal.exception("calcul_lecture", exc)
        etat = (
            "annule"
            if self._annule
            else "panne"
            if processus.state() == QProcess.NotRunning
            else "trop_long"
        )
        self.arreter()
        if etat != "panne":
            self.demarrer()  # le suivant n'attend pas le rechargement de sympy
        return etat, None


def _servir():
    """Cote processus : une question JSON par ligne, une reponse JSON par ligne."""
    sys.path.insert(0, str(SCRIPT.parent))
    import maths_numworks

    sortie, sys.stdout = sys.stdout, sys.stderr  # aucun print parasite
    for ligne in sys.stdin:
        try:
            reponse = maths_numworks.repondre(json.loads(ligne))
        except BaseException:  # y compris RecursionError et MemoryError
            reponse = None
        sortie.write(json.dumps(reponse) + "\n")
        sortie.flush()


if __name__ == "__main__":
    _servir()
