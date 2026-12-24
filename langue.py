"""Choix de la langue de l'interface et traductions (francais -> anglais).

La langue est gardee dans QSettings("Sigma", "barre"), cle « langue ».
Valeurs : « en » (defaut) ou « fr ». Un changement de langue relance Sigma.
Les textes traduisibles vivent dans `locales/fr.json` et `locales/en.json`.
"""

from __future__ import annotations
import journal

import json

from chemins import DOSSIER_RESSOURCES

LANGUES = (("en", "English"), ("fr", "Français"))
_DEFAUT = "en"
_COURANTE = _DEFAUT
_DOSSIER_LOCALES = DOSSIER_RESSOURCES / "locales"
_LOCALES: dict[str, dict] = {}


def _lire_locale(code: str) -> dict:
    """Charge un fichier de traduction ; vide si absent ou invalide."""
    vide = {"textes": {}, "fragments": {}, "prefixes_message": []}
    try:
        with (_DOSSIER_LOCALES / f"{code}.json").open(encoding="utf-8") as fichier:
            donnees = json.load(fichier)
    except (OSError, ValueError):
        return vide
    if not isinstance(donnees, dict):
        return vide
    textes = donnees.get("textes")
    fragments = donnees.get("fragments")
    prefixes = donnees.get("prefixes_message")
    return {
        "textes": textes if isinstance(textes, dict) else {},
        "fragments": fragments if isinstance(fragments, dict) else {},
        "prefixes_message": prefixes if isinstance(prefixes, list) else [],
    }


def _locale(code: str) -> dict:
    if code not in _LOCALES:
        _LOCALES[code] = _lire_locale(code)
    return _LOCALES[code]


# Noms historiques : dictionnaires anglais charges depuis locales/en.json.
_EN = _locale("en")["textes"]
_FRAGMENTS = _locale("en")["fragments"]


def est_fr() -> bool:
    return _COURANTE == "fr"


def langue() -> str:
    return _COURANTE


def nom_langue(code: str | None = None) -> str:
    code = code or _COURANTE
    for cle, nom in LANGUES:
        if cle == code:
            return nom
    return LANGUES[0][1]


def choisir(code: str, reglages=None) -> str:
    global _COURANTE
    if code not in ("fr", "en"):
        code = _DEFAUT
    _COURANTE = code
    if reglages is not None:
        try:
            reglages.setValue("langue", code)
            reglages.sync()
        except Exception as exc:
            journal.exception("langue_reglages", exc)
    return code


def relancer() -> None:
    """Relance Sigma avec la langue choisie (meme executable, memes arguments)."""
    import sys as _sys
    from PySide6.QtCore import QProcess, QProcessEnvironment
    from PySide6.QtWidgets import QApplication
    from chemins import est_fige

    # L'exe PyInstaller extrait ses fichiers dans un dossier _MEI temporaire.
    # Un enfant qui garde les variables _PYI_* reutilise ce dossier ; le parent
    # le supprime en quittant et le nouveau Sigma plante au demarrage.
    env = QProcessEnvironment.systemEnvironment()
    for nom in (
        "_PYI_APPLICATION_HOME_DIR",
        "_PYI_ARCHIVE_FILE",
        "_PYI_PARENT_PROCESS_LEVEL",
        "_PYI_SPLASH_IPC",
    ):
        env.remove(nom)
    if est_fige():
        programme = _sys.executable
        arguments = _sys.argv[1:]
    else:
        from pathlib import Path

        programme = _sys.executable
        pythonw = Path(programme).with_name("pythonw.exe")
        if pythonw.exists():
            programme = str(pythonw)
        arguments = _sys.argv
    processus = QProcess()
    processus.setProgram(programme)
    processus.setArguments(arguments)
    processus.setProcessEnvironment(env)
    processus.startDetached()
    app = QApplication.instance()
    if app is not None:
        app.quit()


def charger(reglages) -> str:
    try:
        code = str(reglages.value("langue", _DEFAUT))
    except Exception:
        code = _DEFAUT
    return choisir(code if code in ("fr", "en") else _DEFAUT)


# ---------------------------------------------------------------- traductions
def _remplacer_fragments(texte: str) -> str:
    if not isinstance(texte, str) or not texte:
        return texte
    fragments = _locale("en")["fragments"]
    for fr in sorted(fragments, key=len, reverse=True):
        if fr in texte:
            texte = texte.replace(fr, fragments[fr])
    return texte


def t(texte):
    """Traduit un texte d'interface. En francais, renvoie le texte tel quel."""
    if not isinstance(texte, str):
        return texte
    textes = _locale(_COURANTE)["textes"]
    if texte in textes:
        return textes[texte]
    if est_fr():
        return texte
    return _remplacer_fragments(texte)


def t_message(texte):
    """Traduit un message d'interface affiche dans la zone de reponse.

    Les reponses du modele ne sont pas touchees : seule une liste de messages
    connus (texte exact ou debut de message d'interface) est traduite.
    """
    if not isinstance(texte, str) or est_fr():
        return texte
    textes = _locale("en")["textes"]
    if texte in textes:
        return textes[texte]
    for debut in _locale("en")["prefixes_message"]:
        if texte.startswith(debut):
            return _remplacer_fragments(texte)
    return texte


# ------------------------------------------------------------ widgets Qt
def traduire_interface(racine):
    """Traduit les textes des widgets et actions d'une fenetre (ou d'un menu)."""
    if racine is None:
        return
    try:
        from PySide6.QtGui import QAction
        from PySide6.QtWidgets import (
            QAbstractButton,
            QComboBox,
            QGroupBox,
            QLabel,
            QLineEdit,
            QListWidget,
            QMenu,
            QPlainTextEdit,
            QTabWidget,
            QTextEdit,
            QWidget,
        )
    except Exception:
        return

    def _attr(obj, prop, getter, setter, trad=True):
        try:
            src = obj.property(prop)
            cur = getter()
            out = obj.property(prop + "_tr")
            if src is None or (cur != out and cur != src):
                src = cur
                out = None
            cible = t(src) if trad else src
            obj.setProperty(prop, src)
            obj.setProperty(prop + "_tr", cible)
            if cur != cible:
                setter(cible)
        except Exception as exc:
            journal.exception("langue_widget", exc)

    widgets = [racine] if isinstance(racine, QWidget) else []
    try:
        widgets += racine.findChildren(QWidget)
    except Exception as exc:
        journal.exception("langue_widgets", exc)
    for w in widgets:
        try:
            if isinstance(w, (QLabel, QAbstractButton)):
                _attr(w, "fr_texte", w.text, w.setText)
            if isinstance(w, QGroupBox):
                _attr(w, "fr_titre", w.title, w.setTitle)
            if isinstance(w, (QLineEdit, QPlainTextEdit, QTextEdit)):
                _attr(w, "fr_place", w.placeholderText, w.setPlaceholderText)
            if isinstance(w, QWidget):
                _attr(w, "fr_fenetre", w.windowTitle, w.setWindowTitle)
                _attr(w, "fr_astuce", w.toolTip, w.setToolTip)
            if isinstance(w, QComboBox):
                textes = []
                for i in range(w.count()):
                    cur = w.itemText(i)
                    item = w.itemData(i, 0x0100)
                    if not isinstance(item, str) or cur != item:
                        item = cur
                    cible = t(item) if item not in ("Français", "English") else item
                    if cur != cible:
                        w.setItemText(i, cible)
                    textes.append(cible)
                w.setProperty("fr_items_tr", textes)
            if isinstance(w, QListWidget):
                for i in range(w.count()):
                    it = w.item(i)
                    src = it.data(0x0100)
                    cur = it.text()
                    if not isinstance(src, str) or (cur != src and cur != t(src)):
                        src = cur
                    cible = t(src)
                    it.setData(0x0100, src)
                    if cur != cible:
                        it.setText(cible)
            if isinstance(w, QTabWidget):
                barre = w.tabBar()
                if barre is not None:
                    for i in range(w.count()):
                        cur = w.tabText(i)
                        src = w.property("fr_onglet_%d" % i)
                        if src is None or (cur != src and cur != t(src)):
                            src = cur
                        cible = t(src)
                        w.setProperty("fr_onglet_%d" % i, src)
                        if cur != cible:
                            w.setTabText(i, cible)
        except Exception as exc:
            journal.exception("langue_onglets", exc)
    try:
        actions = list(racine.actions()) if hasattr(racine, "actions") else []
        actions += racine.findChildren(QAction)
    except Exception:
        actions = []
    for a in actions:
        try:
            _attr(a, "fr_action", a.text, a.setText)
            _attr(a, "fr_astuce_a", a.toolTip, a.setToolTip)
        except Exception as exc:
            journal.exception("langue_actions", exc)
    if isinstance(racine, QMenu):
        for m in racine.findChildren(QMenu):
            for a in m.actions():
                try:
                    _attr(a, "fr_action", a.text, a.setText)
                except Exception as exc:
                    journal.exception("langue_menu", exc)
