"""Couleurs sombres (defaut) ou claires, selon le reglage lu au lancement.

Reglage « theme » dans QSettings("Sigma", "barre") : « sombre » (defaut), « clair » ou
« systeme ». sigma.pyw pose SIGMA_THEME avant d'importer ce module ; un changement dans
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
            r"\Themes\Personalize",
        ) as cle:
            return winreg.QueryValueEx(cle, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


SOMBRE = _sombre()

# Regle 60-30-10 (valeurs claires ; c() donne l'equivalent sombre)
DOMINANTE = "#f8f9fb"  # 60 % : fond des fenetres
SECONDAIRE = "#f0f2f5"  # 30 % : colonne de navigation, cartes, feuille du menu
ACCENT = "#3a6fd8"  # 10 % : action principale, selection, focus. Jamais en decor.

# couleur claire -> couleur sombre (Material 3 : surfaces tonales, palette Google)
_NUIT = {
    # page, surfaces tonales et contours fins
    "#f8f9fb": "#131314",
    "#ffffff": "#1e1f22",
    "#f0f2f5": "#282a2d",
    "#e2e6ec": "#35373b",
    "#e3e6ea": "#313235",
    "#d5d9de": "#3c3e42",
    "#eceff3": "#2b2c2f",
    "#f1f4f9": "#28292c",
    "#f3f7fd": "#18191b",
    "#e9effb": "#242528",
    "#dfe6f5": "#313235",
    "#dde3ee": "#3c3e42",
    "#f7f9fd": "#232427",
    "#eef2fa": "#35373b",
    "#b9bfc6": "#5f6368",
    "#c9d4e6": "#44474c",
    # bleu Google : accent, survol, conteneur tonal, desactive
    "#3a6fd8": "#4285f4",
    "#2f5fc0": "#6a9ff7",
    "#e4ecfb": "#1f2f4d",
    "#a9bfe9": "#2f4a7a",
    "#1f4fb4": "#9bbcf8",
    # textes
    "#1f1f1f": "#e3e3e3",
    "#686b6e": "#9aa0a6",
    "#3c4043": "#e3e3e3",
    "#444746": "#c4c7c5",
    "#a8adb4": "#6f7378",
    # etats : rouge, vert, jaune Google
    "#b3261e": "#f28b82",
    "#fce8e6": "#3a2422",
    "#d93025": "#ea4335",
    "#146c2e": "#81c995",
    "#137333": "#81c995",
    "#e6f4ea": "#1c3325",
    "#8a5a00": "#fdd663",
    "#fef3d9": "#3a321a",
    "#f9ab00": "#fbbc05",
    # coloration du code
    "#6e7781": "#8b949e",
    "#0a3069": "#a5d6ff",
    "#0550ae": "#79c0ff",
    "#8250df": "#d2a8ff",
    "#953800": "#ffa657",
    "#116329": "#7ee787",
    "#cf222e": "#ff7b72",
    "#57606a": "#c9d1d9",
}


def c(texte):
    """Adapte les couleurs #rrggbb d'une chaine (couleur ou feuille CSS)."""
    if not SOMBRE:
        return texte
    return re.sub(r"#[0-9a-fA-F]{6}", lambda m: _NUIT.get(m[0].lower(), m[0]), texte)
