"""Installateur web de Sigma (remplace l'assistant Inno Setup).

Au lancement, un petit carre blanc avec le logo de Sigma s'affiche une seconde.
Puis la fenetre HTML (assets/installateur.html) télécharge Sigma.exe depuis la
derniere release GitHub, montre la progression, installe Sigma pour
l'utilisateur dans %LOCALAPPDATA%\\Programs\\Sigma et ouvre l'application.

- Croix (ou Alt+F4) : arrete le telechargement, supprime les fichiers temporaires
  et le debut de l'installation, puis ferme.
- Reduire : la fenetre passe en arriere-plan, le telechargement continue.
"""
from __future__ import annotations

import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from typing import Callable

from PySide6.QtCore import (
    QCoreApplication,
    QPoint,
    QStandardPaths,
    Qt,
    QTimer,
    QUrl,
    Signal,
)
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

import config
from chemins import DOSSIER_RESSOURCES

NOM_EXE = "Sigma.exe"
URL_SIGMA = f"https://github.com/{config.DEPOT_GITHUB}/releases/latest/download/{NOM_EXE}"
FICHIER_HTML = DOSSIER_RESSOURCES / "assets" / "installateur.html"
FICHIER_LOGO = DOSSIER_RESSOURCES / "logo.png"
FICHIER_ICONE = DOSSIER_RESSOURCES / "logo.ico"
DUREE_DEMARRAGE_MS = 1000


class TelechargementAnnule(Exception):
    """Le visiteur a ferme la fenetre pendant le telechargement."""


def dossier_installation() -> Path:
    """Dossier d'installation par utilisateur (meme emplacement que l'ancien setup)."""
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "Programs" / "Sigma"


def telecharger_sigma(
    destination: Path,
    progres: Callable[[int], None] | None = None,
    arret: threading.Event | None = None,
    url: str = URL_SIGMA,
    timeout: float = 30.0,
    controle: dict | None = None,
) -> int:
    """Telecharge Sigma.exe dans `destination` et rend le nombre d'octets recus.

    `progres` recoit un pourcentage de 0 a 100. `arret` permet d'annuler entre
    deux blocs. Le fichier doit etre un executable Windows (en-tete MZ).
    """
    requete = urllib.request.Request(
        url, headers={"User-Agent": f"Sigma-Installer/{config.VERSION}"}
    )
    with urllib.request.urlopen(requete, timeout=timeout) as reponse:
        if controle is not None:
            controle["reponse"] = reponse
        try:
            total = int(reponse.headers.get("Content-Length") or 0)
        except (TypeError, ValueError):
            total = 0
        recus = 0
        dernier = -1
        with open(destination, "wb") as fichier:
            while True:
                if arret is not None and arret.is_set():
                    raise TelechargementAnnule()
                bloc = reponse.read(256 * 1024)
                if not bloc:
                    break
                fichier.write(bloc)
                recus += len(bloc)
                if progres is not None and total:
                    pourcentage = min(99, int(recus * 100 / total))
                    if pourcentage != dernier:
                        dernier = pourcentage
                        progres(pourcentage)
    if arret is not None and arret.is_set():
        raise TelechargementAnnule()
    if recus <= 0:
        raise OSError("Le fichier téléchargé est vide.")
    with open(destination, "rb") as fichier:
        if fichier.read(2) != b"MZ":
            raise OSError("Le fichier téléchargé n'est pas un exécutable Windows.")
    if progres is not None:
        progres(100)
    return recus


def lancer_sigma(exe: Path) -> None:
    """Ouvre Sigma directement, sans attendre l'installateur."""
    creation = 0
    if sys.platform == "win32":
        creation = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
            subprocess, "CREATE_NEW_PROCESS_GROUP", 0
        )
    subprocess.Popen(
        [str(exe)],
        cwd=str(exe.parent),
        close_fds=True,
        creationflags=creation,
    )


def _creer_raccourci(lien: Path, cible: Path) -> None:
    """Cree un raccourci .lnk Windows vers Sigma.exe."""
    if sys.platform != "win32":
        return
    lien.parent.mkdir(parents=True, exist_ok=True)
    script = (
        "$s = New-Object -ComObject WScript.Shell; "
        "$l = $s.CreateShortcut($env:SIGMA_LIEN); "
        "$l.TargetPath = $env:SIGMA_CIBLE; "
        "$l.WorkingDirectory = $env:SIGMA_DOSSIER; "
        "$l.IconLocation = $env:SIGMA_CIBLE + ',0'; "
        "$l.Description = 'Sigma'; "
        "$l.Save()"
    )
    environnement = dict(
        os.environ,
        SIGMA_LIEN=str(lien),
        SIGMA_CIBLE=str(cible),
        SIGMA_DOSSIER=str(cible.parent),
    )
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        env=environnement,
        check=False,
        timeout=30,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def creer_raccourcis(exe: Path) -> list[Path]:
    """Cree les raccourcis Bureau et Menu Demarrer comme l'ancien assistant."""
    if sys.platform != "win32":
        return []
    crees: list[Path] = []
    bureau = QStandardPaths.writableLocation(QStandardPaths.DesktopLocation)
    if bureau:
        lien = Path(bureau) / "Sigma.lnk"
        try:
            _creer_raccourci(lien, exe)
            if lien.exists():
                crees.append(lien)
        except Exception:
            pass
    appdata = os.environ.get("APPDATA")
    if appdata:
        lien = Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Sigma" / "Sigma.lnk"
        try:
            _creer_raccourci(lien, exe)
            if lien.exists():
                crees.append(lien)
        except Exception:
            pass
    return crees


class CarreDemarrage(QWidget):
    """Tout petit carre blanc avec le logo Sigma, affiche une seconde."""

    def __init__(self) -> None:
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(112, 112)
        self.setWindowTitle("Sigma")
        if FICHIER_ICONE.exists():
            self.setWindowIcon(QIcon(str(FICHIER_ICONE)))
        mise = QVBoxLayout(self)
        mise.setContentsMargins(0, 0, 0, 0)
        mise.setAlignment(Qt.AlignCenter)
        logo = QLabel(self)
        pix = QPixmap(str(FICHIER_LOGO))
        if not pix.isNull():
            logo.setPixmap(pix.scaled(72, 72, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        logo.setAlignment(Qt.AlignCenter)
        logo.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        mise.addWidget(logo)
        ecran = QGuiApplication.primaryScreen().availableGeometry()
        self.move(ecran.center() - QPoint(56, 56))

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ffffff"))
        p.drawRoundedRect(self.rect().adjusted(0, 0, -1, -1), 20, 20)
        p.end()


class FenetreInstallateur(QWidget):
    """Fenetre sans cadre qui affiche assets/installateur.html et pilote le telechargement."""

    page_chargee = Signal(bool)

    def __init__(self) -> None:
        super().__init__(None, Qt.FramelessWindowHint | Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet("background: transparent;")
        self.setFixedSize(720, 390)
        self.setWindowTitle("Sigma — Installation")
        if FICHIER_ICONE.exists():
            self.setWindowIcon(QIcon(str(FICHIER_ICONE)))
        mise = QVBoxLayout(self)
        mise.setContentsMargins(0, 0, 0, 0)
        self._vue = QWebEngineView(self)
        self._vue.setAttribute(Qt.WA_TranslucentBackground)
        self._vue.setStyleSheet("background: transparent;")
        self._vue.setContextMenuPolicy(Qt.NoContextMenu)
        self._page = self._vue.page()
        self._page.setBackgroundColor(QColor(0, 0, 0, 0))
        self._page.urlChanged.connect(self._sur_url)
        self._page.loadFinished.connect(self.page_chargee.emit)
        mise.addWidget(self._vue)

        ecran = QGuiApplication.primaryScreen().availableGeometry()
        self.move(ecran.center() - QPoint(360, 195))

        self._dossier_temp: Path | None = None
        self._fichier_temp: Path | None = None
        self._fichier_pret: str | None = None
        self._fil: threading.Thread | None = None
        self._arret = threading.Event()
        self._controle: dict = {}
        self._annule = False
        self._termine = False
        self._demarre = False
        self._dossier_cree = False
        self._exe_existait = False
        self._cible_installee: Path | None = None

        self._file: queue.Queue = queue.Queue()
        self._timer_file = QTimer(self)
        self._timer_file.setInterval(50)
        self._timer_file.timeout.connect(self._lire_file)

    # ------------------------------------------------------------- interface
    def charger_page(self) -> None:
        self._vue.setUrl(QUrl.fromLocalFile(str(FICHIER_HTML)))

    def _executer_js(self, code: str) -> None:
        if self._page is not None:
            self._page.runJavaScript(code)

    def _sur_progres(self, pourcentage: int) -> None:
        self._executer_js(f"window.setDownloadProgress && window.setDownloadProgress({int(pourcentage)});")

    def _sur_erreur(self, message: str) -> None:
        self._executer_js(
            "window.setDownloadError && window.setDownloadError(" + json.dumps(message) + ");"
        )

    def _sur_url(self, url: QUrl) -> None:
        fragment = url.fragment()
        if fragment.startswith("reduire"):
            self.reduire()
        elif fragment.startswith("fermer"):
            self.fermer()

    # ------------------------------------------------------------ fenetre
    def reduire(self) -> None:
        """Reduire : la fenetre n'est plus au premier plan, le telechargement continue."""
        self.showMinimized()

    def fermer(self) -> None:
        """Croix : ferme et nettoie le debut de l'installation."""
        self.close()

    def closeEvent(self, event) -> None:
        if self._termine:
            self._supprimer_temp()
            event.accept()
            return
        self._annuler_et_nettoyer()
        event.accept()

    # --------------------------------------------------------- telechargement
    def demarrer(self) -> None:
        if self._demarre:
            return
        self._demarre = True
        self._dossier_temp = Path(tempfile.mkdtemp(prefix="sigma-install-"))
        self._fichier_temp = self._dossier_temp / NOM_EXE
        self._timer_file.start()
        self._fil = threading.Thread(
            target=self._telecharger, name="sigma-telechargement", daemon=True
        )
        self._fil.start()

    def _telecharger(self) -> None:
        try:
            assert self._fichier_temp is not None
            telecharger_sigma(
                self._fichier_temp,
                progres=lambda p: self._file.put(("progres", p)),
                arret=self._arret,
                controle=self._controle,
            )
            if not self._arret.is_set() and not self._annule:
                self._file.put(("termine", str(self._fichier_temp)))
        except TelechargementAnnule:
            pass
        except Exception as exc:  # reseau, HTTP, disque...
            if not self._arret.is_set() and not self._annule:
                self._file.put(("erreur", str(exc)))

    def _lire_file(self) -> None:
        while True:
            try:
                genre, valeur = self._file.get_nowait()
            except queue.Empty:
                return
            if genre == "progres":
                self._sur_progres(int(valeur))
            elif genre == "termine":
                self._timer_file.stop()
                self._sur_termine(str(valeur))
            elif genre == "erreur":
                self._timer_file.stop()
                self._sur_erreur(str(valeur))

    def _sur_termine(self, chemin: str) -> None:
        if self._annule or self._termine:
            return
        self._fichier_pret = chemin
        QTimer.singleShot(450, self._installer_et_ouvrir)

    def _installer_et_ouvrir(self) -> None:
        if self._annule or self._termine or not self._fichier_pret:
            return
        part = None
        try:
            dossier = dossier_installation()
            self._dossier_cree = not dossier.exists()
            dossier.mkdir(parents=True, exist_ok=True)
            cible = dossier / NOM_EXE
            self._exe_existait = cible.exists()
            part = dossier / (NOM_EXE + ".part")
            shutil.copyfile(self._fichier_pret, part)
            os.replace(part, cible)
            part = None
            self._cible_installee = cible
            try:
                creer_raccourcis(cible)
            except Exception:
                pass
            lancer_sigma(cible)
            self._termine = True
            self._supprimer_temp()
            self.close()
            application = QApplication.instance()
            if application is not None:
                application.quit()
        except Exception as exc:
            if part is not None:
                try:
                    part.unlink()
                except OSError:
                    pass
            self._sur_erreur(str(exc))

    # ------------------------------------------------------------- nettoyage
    def _supprimer_temp(self) -> None:
        if self._dossier_temp is not None:
            shutil.rmtree(self._dossier_temp, ignore_errors=True)
            self._dossier_temp = None

    def _annuler_et_nettoyer(self) -> None:
        """Arrete le fil de telechargement et supprime le debut de l'installation."""
        self._annule = True
        self._arret.set()
        self._timer_file.stop()
        reponse = self._controle.get("reponse")
        if reponse is not None:
            try:
                reponse.close()
            except Exception:
                pass
        fil = self._fil
        if fil is not None and fil.is_alive():
            fil.join(timeout=2.0)
        self._supprimer_temp()
        if self._dossier_cree and not self._termine:
            dossier = dossier_installation()
            cible = dossier / NOM_EXE
            if self._cible_installee is not None and not self._exe_existait:
                try:
                    cible.unlink()
                except OSError:
                    pass
            try:
                (dossier / (NOM_EXE + ".part")).unlink()
            except OSError:
                pass
            try:
                dossier.rmdir()
            except OSError:
                pass


def main(argv: list[str] | None = None) -> int:
    if QApplication.instance() is None:
        QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    application = QApplication.instance() or QApplication(list(argv) if argv is not None else sys.argv)
    application.setApplicationName("Sigma")
    if FICHIER_ICONE.exists():
        application.setWindowIcon(QIcon(str(FICHIER_ICONE)))

    debut = time.monotonic()
    demarrage = CarreDemarrage()
    demarrage.show()
    application.processEvents()

    fenetre = FenetreInstallateur()
    etat = {"pret": False, "delai": False, "affiche": False}

    def afficher() -> None:
        if etat["affiche"] or not (etat["pret"] and etat["delai"]):
            return
        etat["affiche"] = True
        fenetre.show()
        fenetre.raise_()
        fenetre.activateWindow()
        demarrage.close()
        fenetre.demarrer()

    def page_prete(ok: bool) -> None:
        etat["pret"] = True
        if not ok:
            fenetre._sur_erreur("Impossible de charger l'interface de l'installateur.")
        afficher()

    def fin_delai() -> None:
        etat["delai"] = True
        afficher()

    fenetre.page_chargee.connect(page_prete)
    fenetre.charger_page()
    reste = max(0, int(DUREE_DEMARRAGE_MS - (time.monotonic() - debut) * 1000))
    QTimer.singleShot(reste, fin_delai)
    return application.exec()


if __name__ == "__main__":
    sys.exit(main())
