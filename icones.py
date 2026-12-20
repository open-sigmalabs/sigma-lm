"""Petites icones vectorielles (traits fins) de la barre laterale des Reglages.

Dessinees au lancement avec QPainter : pas de fichier image, bien nettes sur tous les ecrans,
et leur couleur suit le theme (clair ou sombre).
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap

NOMS = ("modele", "confidentialite", "systeme", "mcp", "mode")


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
