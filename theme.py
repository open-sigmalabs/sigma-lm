"""Couleurs claires ou sombres, selon le reglage de Windows au lancement.

Reglage « theme » dans QSettings("Sigma", "barre") : « systeme » (defaut), « clair » ou
« sombre ». sigma.pyw pose SIGMA_THEME avant d'importer ce module ; un changement dans
Reglages → Systeme relance Sigma.
"""
import os
import re
import sys

CHOIX = (("systeme", "Système"), ("clair", "Clair"), ("sombre", "Sombre"))


def _sombre():
    force = str(os.environ.get("SIGMA_THEME", "")).strip().lower()  # "clair" ou "sombre"
    if force in ("clair", "sombre"):
        return force == "sombre"
    if sys.platform != "win32":
        return False
    import winreg
    try:
        with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion"
                r"\Themes\Personalize") as cle:
            return winreg.QueryValueEx(cle, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


SOMBRE = _sombre()

# couleur claire -> couleur sombre
_NUIT = {
    # fonds et bordures
    "#ffffff": "#1e1f20", "#f0f2f5": "#2d2f31", "#e2e6ec": "#3c3f42",
    "#e3e6ea": "#3a3d40", "#eceff3": "#333537", "#fce8e6": "#4a2523",
    "#f3f7fd": "#18191b", "#e9effb": "#282a2d", "#dfe6f5": "#3a3d40",
    "#dde3ee": "#45484c", "#f7f9fd": "#303235", "#eef2fa": "#3a3d40",
    "#f1f4f9": "#303236", "#d5d9de": "#4a4d51", "#b9bfc6": "#5f6368",
    "#c9d4e6": "#4a4d51", "#e4ecfb": "#1f4272",
    # fond de page quasi blanc, accent bleu doux unique (clair -> sombre)
    "#f8f9fb": "#17181a", "#3a6fd8": "#7aa7f2", "#2f5fc0": "#9dbcf5", "#a9bfe9": "#34496f",
    # textes
    "#1f1f1f": "#e8eaed", "#686b6e": "#9aa0a6", "#3c4043": "#e3e3e3",
    "#444746": "#c4c7c5", "#a8adb4": "#6f7378", "#b3261e": "#f2b8b5",
    "#1f4fb4": "#8ab4f8",
    # pastilles d'etat
    "#146c2e": "#81c995", "#e6f4ea": "#1f3a26",
    "#8a5a00": "#fdd663", "#fef3d9": "#443a1f",
    # coloration du code
    "#6e7781": "#8b949e", "#0a3069": "#a5d6ff", "#0550ae": "#79c0ff",
    "#8250df": "#d2a8ff", "#953800": "#ffa657", "#116329": "#7ee787",
    "#cf222e": "#ff7b72", "#57606a": "#c9d1d9",
}


def c(texte):
    """Adapte les couleurs #rrggbb d'une chaine (couleur ou feuille CSS)."""
    if not SOMBRE:
        return texte
    return re.sub(r"#[0-9a-fA-F]{6}",
                  lambda m: _NUIT.get(m[0].lower(), m[0]), texte)
