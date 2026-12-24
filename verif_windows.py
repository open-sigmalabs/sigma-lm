"""Verifie sur TA machine ce que les tests hors Windows ne peuvent pas verifier.

    py -3.12 verif_windows.py

N'envoie rien sur Internet, ne touche pas a ta cle ni a tes reglages. Le seul
programme ferme est une petite fenetre que le script ouvre lui-meme.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
sys.path.insert(0, str(DOSSIER))

import journal  # noqa: E402

RESULTATS: list[tuple[str, bool, str]] = []


def controle(titre):
    def decorer(fonction):
        try:
            detail = fonction() or ""
            RESULTATS.append((titre, True, detail))
        except Exception as exc:
            RESULTATS.append((titre, False, f"{type(exc).__name__} : {exc}"))
        ok, detail = RESULTATS[-1][1:]
        journal.console(
            f"[{'OK' if ok else 'ECHEC'}] {titre}  {detail}",
            module="verif_windows",
            action="controle",
        )
        return fonction

    return decorer


def main() -> int:
    if sys.platform != "win32":
        journal.console(
            "Ce script se lance sous Windows.", module="verif_windows", action="plateforme"
        )
        return 2

    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(sys.argv)

    @controle("Chiffrement de la cle (ML-KEM + DPAPI)")
    def chiffrement():
        import securite

        secret = "nvapi-essai-local"
        chiffre = securite.proteger(secret)
        assert chiffre != secret, "la cle est restee en clair"
        assert securite.reveler(chiffre) == secret, "dechiffrement different"
        if not chiffre.startswith(securite.PREFIXE_PQ):
            raise AssertionError("DPAPI seul : cryptography >= 48 manque")
        return "enveloppe pq:"

    @controle("Calculs dans un processus separe, sous pythonw")
    def calculs():
        import calcul

        pythonw = str(Path(sys.executable).with_name("pythonw.exe"))
        assert Path(pythonw).exists(), "pythonw.exe introuvable"
        calculateur = calcul.Calculateur(commande=[pythonw, str(calcul.SCRIPT)])
        try:
            etat, reponse = calculateur.calculer("dérivée de x^3", delai=40)
            assert etat == "ok" and reponse and "3 x^{2}" in reponse, etat
            assert calculateur.calculer("intégrale de 1/(x^7+x+1)", delai=2)[0] == "trop_long"
        finally:
            calculateur.arreter()
        return "reponse puis interruption"

    @controle("Fermeture douce d'une application (WM_CLOSE)")
    def fermeture():
        import apps_controle

        fenetre = subprocess.Popen(
            [
                sys.executable,
                "-c",
                (
                    "import sys; from PySide6.QtWidgets import QApplication, QWidget;"
                    "a=QApplication(sys.argv); w=QWidget(); w.setWindowTitle('essai Sigma'); w.show(); a.exec()"
                ),
            ]
        )
        try:
            time.sleep(3)
            assert apps_controle.demander_fermeture({fenetre.pid}), "aucune fenetre trouvee"
            fenetre.wait(timeout=8)
        finally:
            if fenetre.poll() is None:
                fenetre.kill()
        return "la fenetre d'essai s'est fermee"

    @controle("Sigma se protege contre sa propre fermeture")
    def protection():
        import apps_controle

        protege, _ = apps_controle.est_processus_protege(
            os.getpid(), "python.exe", ["python.exe", "sigma.pyw"]
        )
        assert protege

    @controle("Capture d'ecran")
    def ecran():
        image = app.primaryScreen().grabWindow(0)
        assert not image.isNull() and image.width() > 100, "image vide"
        return f"{image.width()} x {image.height()}"

    @controle("Rendu des formules et des graphiques")
    def rendu():
        import markdown_vue
        import maths_numworks

        vue = markdown_vue.Vue()
        vue.resize(560, 900)
        vue.regler_largeur(540)
        vue.rendre(maths_numworks.repondre("étude de f(x) = (x^2-4)/(x-1)"))
        app.processEvents()
        cible = DOSSIER / "verif_formules.png"
        assert vue.grab().save(str(cible)), "image non enregistree"
        return f"regarde {cible.name}"

    echecs = sum(not ok for _, ok, _ in RESULTATS)
    bilan = f"\n{len(RESULTATS) - echecs}/{len(RESULTATS)} controles reussis." + (
        " Copie ces lignes dans la discussion pour corriger." if echecs else ""
    )
    journal.console(bilan, module="verif_windows", action="bilan", echecs=echecs)
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
