"""Petites icones vectorielles (traits fins) de la barre laterale des Reglages et du menu.

Dessinees au lancement avec QPainter : pas de fichier image, bien nettes sur tous les ecrans,
et leur couleur suit le theme (clair ou sombre).
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPen, QPixmap

NOMS = ("modele", "confidentialite", "systeme", "mcp", "mode", "voix", "ok", "plus", "export",
        "aide", "info", "quitter", "actualiser", "media", "image", "document", "capture",
        "eclair", "ampoule", "barre", "globe", "lecon", "chevron",
        "boussole", "ecran_local", "nuage", "cle", "ok_cercle", "fermer")


def _tracer(p: QPainter, nom: str) -> None:
    """Dessin sur une grille de 24 x 24."""
    if nom == "modele":              # puce : carre et broches
        p.drawRoundedRect(QRectF(7, 7, 10, 10), 2.5, 2.5)
        for x in (10, 14):
            p.drawLine(QPointF(x, 3.5), QPointF(x, 7))
            p.drawLine(QPointF(x, 17), QPointF(x, 20.5))
            p.drawLine(QPointF(3.5, x), QPointF(7, x))
            p.drawLine(QPointF(17, x), QPointF(20.5, x))
    elif nom == "confidentialite":   # cadenas
        p.drawRoundedRect(QRectF(5.5, 10.5, 13, 9.5), 2.5, 2.5)
        p.drawArc(QRectF(8, 4, 8, 10), 0, 180 * 16)
        p.drawPoint(QPointF(12, 15.2))
    elif nom == "systeme":           # engrenage
        p.drawEllipse(QPointF(12, 12), 3.2, 3.2)
        p.drawEllipse(QPointF(12, 12), 6.5, 6.5)
        for k in range(8):
            p.save()
            p.translate(12, 12)
            p.rotate(45 * k)
            p.drawLine(QPointF(0, -6.5), QPointF(0, -9))
            p.restore()
    elif nom == "mcp":               # prise : deux noeuds relies
        p.drawEllipse(QPointF(7, 12), 2.8, 2.8)
        p.drawEllipse(QPointF(17, 12), 2.8, 2.8)
        p.drawLine(QPointF(9.8, 12), QPointF(14.2, 12))
        p.drawLine(QPointF(3.5, 12), QPointF(4.2, 12))
        p.drawLine(QPointF(19.8, 12), QPointF(20.5, 12))
    elif nom == "ok":                # coche
        p.drawLine(QPointF(5.5, 12.5), QPointF(10, 17))
        p.drawLine(QPointF(10, 17), QPointF(18.5, 7.5))
    elif nom == "fermer":
        p.drawLine(QPointF(6, 6), QPointF(18, 18))
        p.drawLine(QPointF(18, 6), QPointF(6, 18))
    elif nom == "plus":
        p.drawLine(QPointF(12, 5), QPointF(12, 19))
        p.drawLine(QPointF(5, 12), QPointF(19, 12))
    elif nom == "export":            # fleche vers le haut hors d'une boite
        p.drawLine(QPointF(12, 15), QPointF(12, 4.5))
        p.drawLine(QPointF(8, 8.5), QPointF(12, 4.5))
        p.drawLine(QPointF(16, 8.5), QPointF(12, 4.5))
        p.drawArc(QRectF(5, 9, 14, 11), 180 * 16, 180 * 16)
    elif nom == "aide":              # cercle et point d'interrogation
        p.drawEllipse(QPointF(12, 12), 8, 8)
        p.drawArc(QRectF(9.2, 8, 5.6, 5.2), 180 * 16, -200 * 16)
        p.drawPoint(QPointF(12, 16.5))
    elif nom == "info":
        p.drawEllipse(QPointF(12, 12), 8, 8)
        p.drawLine(QPointF(12, 11), QPointF(12, 16))
        p.drawPoint(QPointF(12, 8))
    elif nom == "quitter":           # symbole marche/arret
        p.drawArc(QRectF(5.5, 5.5, 13, 13), 120 * 16, -300 * 16)
        p.drawLine(QPointF(12, 3.5), QPointF(12, 11))
    elif nom == "actualiser":
        p.drawArc(QRectF(5, 5, 14, 14), 40 * 16, 280 * 16)
        p.drawLine(QPointF(17.5, 3.5), QPointF(18.5, 8))
        p.drawLine(QPointF(18.5, 8), QPointF(14, 8.5))
    elif nom == "voix":              # micro
        p.drawRoundedRect(QRectF(9, 3.5, 6, 11), 3, 3)
        p.drawArc(QRectF(5.5, 7, 13, 12), 200 * 16, 140 * 16)
        p.drawLine(QPointF(12, 18.5), QPointF(12, 21))
        p.drawLine(QPointF(8.5, 21), QPointF(15.5, 21))
    elif nom == "media":             # ecran + lecture
        p.drawRoundedRect(QRectF(3.5, 4.5, 17, 13), 2.5, 2.5)
        p.drawLine(QPointF(10, 8.5), QPointF(10, 13.5))
        p.drawLine(QPointF(10, 8.5), QPointF(14.5, 11))
        p.drawLine(QPointF(10, 13.5), QPointF(14.5, 11))
        p.drawLine(QPointF(8, 20), QPointF(16, 20))
    elif nom == "image":             # cadre photo + montagne
        p.drawRoundedRect(QRectF(4, 5, 16, 14), 2.5, 2.5)
        p.drawEllipse(QPointF(9, 9.5), 1.3, 1.3)
        p.drawLine(QPointF(5.5, 16.5), QPointF(10, 12.5))
        p.drawLine(QPointF(10, 12.5), QPointF(13.5, 15.5))
        p.drawLine(QPointF(13.5, 15.5), QPointF(16, 13))
        p.drawLine(QPointF(16, 13), QPointF(18.5, 16.5))
    elif nom == "document":          # feuille
        p.drawRoundedRect(QRectF(6, 3.5, 12, 17), 2, 2)
        p.drawLine(QPointF(9, 8.5), QPointF(15, 8.5))
        p.drawLine(QPointF(9, 12), QPointF(15, 12))
        p.drawLine(QPointF(9, 15.5), QPointF(13, 15.5))
    elif nom == "capture":           # viseur de capture d'ecran
        for x0, y0, dx, dy in ((4.5, 4.5, 4, 4), (19.5, 4.5, -4, 4),
                               (4.5, 19.5, 4, -4), (19.5, 19.5, -4, -4)):
            p.drawLine(QPointF(x0, y0), QPointF(x0 + dx, y0))
            p.drawLine(QPointF(x0, y0), QPointF(x0, y0 + dy))
        p.drawEllipse(QPointF(12, 12), 2.8, 2.8)
    elif nom == "eclair":            # actions rapides
        p.drawLine(QPointF(13, 3.5), QPointF(7, 13))
        p.drawLine(QPointF(7, 13), QPointF(12, 13))
        p.drawLine(QPointF(12, 13), QPointF(11, 20.5))
        p.drawLine(QPointF(11, 20.5), QPointF(17, 11))
        p.drawLine(QPointF(17, 11), QPointF(12, 11))
        p.drawLine(QPointF(12, 11), QPointF(13, 3.5))
    elif nom == "ampoule":           # skill
        p.drawArc(QRectF(7, 4, 10, 10), -40 * 16, 260 * 16)
        p.drawLine(QPointF(9.5, 14), QPointF(9.5, 17.5))
        p.drawLine(QPointF(14.5, 14), QPointF(14.5, 17.5))
        p.drawLine(QPointF(9.5, 17.5), QPointF(14.5, 17.5))
        p.drawLine(QPointF(10.5, 20), QPointF(13.5, 20))
    elif nom == "barre":             # pilule barre
        p.drawRoundedRect(QRectF(4, 8, 16, 8), 4, 4)
        p.drawLine(QPointF(8, 12), QPointF(14, 12))
    elif nom == "globe":             # web
        p.drawEllipse(QPointF(12, 12), 8, 8)
        p.drawEllipse(QPointF(12, 12), 3.5, 8)
        p.drawLine(QPointF(4, 12), QPointF(20, 12))
    elif nom == "lecon":             # toque / apprentissage
        p.drawLine(QPointF(3.5, 10), QPointF(12, 6))
        p.drawLine(QPointF(12, 6), QPointF(20.5, 10))
        p.drawLine(QPointF(20.5, 10), QPointF(12, 14))
        p.drawLine(QPointF(12, 14), QPointF(3.5, 10))
        p.drawArc(QRectF(7, 12, 10, 6), 180 * 16, 180 * 16)
        p.drawLine(QPointF(20, 10.5), QPointF(20, 16))
    elif nom == "chevron":           # fleche droite >
        p.drawLine(QPointF(8.5, 5.5), QPointF(15.5, 12))
        p.drawLine(QPointF(15.5, 12), QPointF(8.5, 18.5))
    elif nom == "boussole":          # boussole (Accueil guide)
        p.drawEllipse(QPointF(12, 12), 8, 8)
        p.drawLine(QPointF(15.2, 8.8), QPointF(10.5, 10.5))
        p.drawLine(QPointF(10.5, 10.5), QPointF(8.8, 15.2))
        p.drawLine(QPointF(8.8, 15.2), QPointF(13.5, 13.5))
        p.drawLine(QPointF(13.5, 13.5), QPointF(15.2, 8.8))
    elif nom == "ecran_local":       # ordinateur portable / ecran (Modele local)
        p.drawRoundedRect(QRectF(4.5, 5.5, 15, 10), 2, 2)
        p.drawLine(QPointF(3, 18), QPointF(21, 18))
        p.drawLine(QPointF(9.5, 15.5), QPointF(14.5, 15.5))
    elif nom == "nuage":             # nuage (Modele en ligne)
        p.drawArc(QRectF(7, 6.5, 8.5, 8.5), 10 * 16, 175 * 16)
        p.drawArc(QRectF(3.8, 10.2, 6.5, 6.5), 90 * 16, 180 * 16)
        p.drawArc(QRectF(13.2, 9.8, 6.8, 6.8), -90 * 16, 185 * 16)
        p.drawLine(QPointF(7, 16.7), QPointF(16.6, 16.7))
    elif nom == "cle":               # cle (Cle API)
        p.drawEllipse(QPointF(7.8, 12), 3.6, 3.6)
        p.drawLine(QPointF(11.4, 12), QPointF(20.5, 12))
        p.drawLine(QPointF(17.5, 12), QPointF(17.5, 15.2))
        p.drawLine(QPointF(20.2, 12), QPointF(20.2, 14.5))
    elif nom == "ok_cercle":         # coche dans cercle (Tests de demarrage)
        p.drawEllipse(QPointF(12, 12), 8, 8)
        p.drawLine(QPointF(8.5, 12.2), QPointF(11, 14.8))
        p.drawLine(QPointF(11, 14.8), QPointF(15.8, 9.5))
    else:                            # mode : curseurs
        for y, x in ((7, 9), (12, 15), (17, 8)):
            p.drawLine(QPointF(4.5, y), QPointF(19.5, y))
            p.setBrush(p.pen().color())
            p.drawEllipse(QPointF(x, y), 2.1, 2.1)
            p.setBrush(Qt.NoBrush)


def icone(nom: str, couleur: str, cote: int = 20) -> QIcon:
    """Icone `nom` (voir NOMS) de la couleur donnee, nette sur les ecrans a forte densite."""
    echelle = 2
    pix = QPixmap(cote * echelle, cote * echelle)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(cote * echelle / 24, cote * echelle / 24)
    p.setPen(QPen(QColor(couleur), 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    _tracer(p, nom)
    p.end()
    pix.setDevicePixelRatio(echelle)
    return QIcon(pix)


def fichier_coche(couleur: str) -> str:
    """Chemin d'un petit PNG de coche (pour l'indicateur des cases a cocher, dans les feuilles de style).

    Le fichier est recree si besoin dans le dossier temporaire ; renvoie "" si l'ecriture echoue
    (la case reste alors lisible : seule la coche manque).
    """
    import tempfile
    from pathlib import Path
    cote = 32
    pix = QImage(cote, cote, QImage.Format_ARGB32)   # QImage : marche avant la creation de QApplication
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(couleur), 3.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawLine(QPointF(8, 17), QPointF(14, 23))
    p.drawLine(QPointF(14, 23), QPointF(24, 10))
    p.end()
    try:
        dossier = Path(tempfile.gettempdir()) / "sigma_ui"
        dossier.mkdir(parents=True, exist_ok=True)
        chemin = dossier / f"coche_{couleur.lstrip('#')}.png"
        if not chemin.exists() and not pix.save(str(chemin), "PNG"):
            return ""
        return chemin.as_posix()
    except OSError:
        return ""
