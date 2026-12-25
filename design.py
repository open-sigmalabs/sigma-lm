"""Design system de Sigma : rayons, elevation et anneau de focus.

Source unique des valeurs de forme : les fenetres ne redessinent plus leurs ombres.
Les couleurs restent dans theme.py (clair/sombre) et interface.py (roles).
"""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPen

from theme import SOMBRE

# Espacement : grille de 4 px. Le pas dit la relation entre deux elements.
E1 = 4  # un libelle et sa valeur ou sa description
E2 = 8  # controles d'un meme groupe
E3 = 12  # marge interne horizontale, icone et texte
E4 = 16  # blocs d'une meme page, marge interne d'une carte
E6 = 24  # marges de fenetre, sections
E8 = 32  # grande separation
CONTROLE = 36  # hauteur des boutons et champs
COLONNE = 252  # colonne secondaire des reglages : 30 % de la carte (844 px)

# Rayons (px) : une echelle courte, du plus petit au plus grand
RAYON_S = 10  # lignes de menu, petits controles
RAYON_M = 16  # menus flottants
RAYON_L = 20  # cartes et fenetres
RAYON_BARRE = 26  # barre de saisie

# Elevation : (etalement, decalage vertical, opacite) — contact, puis ambiance
_OMBRES = (
    ((1, 1, 14), (3, 2, 8), (6, 4, 4), (10, 6, 2), (14, 8, 1))
    if not SOMBRE
    else ((1, 1, 60), (3, 2, 30), (6, 4, 16), (10, 6, 8), (14, 8, 4))
)


def ombre_portee(p, r: QRectF, rayon: float) -> None:
    """Ombre neutre a deux niveaux sous une surface (a peindre avant son fond)."""
    p.save()
    p.setPen(Qt.NoPen)
    for etale, dy, alpha in reversed(_OMBRES):
        p.setBrush(QColor(0, 0, 0, alpha) if SOMBRE else QColor(16, 24, 40, alpha))
        p.drawRoundedRect(
            r.adjusted(-etale, -etale + dy, etale, etale + dy), rayon + etale, rayon + etale
        )
    p.restore()


def anneau_focus(p, r: QRectF, rayon: float, accent: str) -> None:
    """Contour d'accent fin + halo leger : « vous pouvez ecrire ici »."""
    p.save()
    p.setBrush(Qt.NoBrush)
    for largeur, alpha in ((5.0, 34), (1.4, 220)):
        couleur = QColor(accent)
        couleur.setAlpha(alpha)
        p.setPen(QPen(couleur, largeur))
        p.drawRoundedRect(r, rayon, rayon)
    p.restore()
