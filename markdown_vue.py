"""Rendu Markdown pour Sigma (façade).

Le parser, les styles, les blocs et le renderer vivent dans des modules
dedies ; ce fichier garde les noms historiques pour les appelants.
"""

from __future__ import annotations

from bloc_carte import BlocCarte  # noqa: F401
from formules import BlocFormule  # noqa: F401
from markdown_blocs import (  # noqa: F401
    BlocCode,
    BlocSources,
    BlocTableau,
    BlocTexte,
    Pastille,
)
from markdown_parser import (  # noqa: F401
    _LATEX_SYMBOLES,
    _SUBSCRIPTS,
    _SUPERSCRIPTS,
    LIGNE_SEPARATEUR,
    cellules,
    decouper,
    formater_latex,
)
from markdown_renderer import (  # noqa: F401
    BlocGraphique,
    BlocImage,
    Vue,
    _fmt_axe,
    _pas_grille,
    _ZoneClic,
    joli,
)
from markdown_styles import (  # noqa: F401
    BORD,
    CODE_BORD,
    CODE_CORPS,
    CODE_ENTETE,
    COULEURS_CODE,
    DOUX,
    GRIS_ENTETE,
    SEPARATEUR,
    TEXTE,
    colorer,
    couleur_jeton,
)
