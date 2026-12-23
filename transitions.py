"""Micro-transitions : fondus et glissements courts, communs à toute l'interface."""

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QVariantAnimation
from PySide6.QtWidgets import QGraphicsOpacityEffect

DUREE = 170


def animer(proprietaire, appliquer, debut=0.0, fin=1.0, duree=DUREE):
    """Anime une valeur et la passe à `appliquer` ; l'animation se détruit seule."""
    a = QVariantAnimation(proprietaire)
    a.setDuration(duree)
    a.setStartValue(float(debut))
    a.setEndValue(float(fin))
    a.setEasingCurve(QEasingCurve.OutCubic)
    a.valueChanged.connect(appliquer)
    a.start(QVariantAnimation.DeleteWhenStopped)
    return a


def apparaitre(widget, duree=DUREE):
    """Fondu d'entrée d'un élément ; l'effet est retiré ensuite (texte net)."""
    effet = QGraphicsOpacityEffect(widget)
    effet.setOpacity(0.0)
    widget.setGraphicsEffect(effet)
    a = QPropertyAnimation(effet, b"opacity", widget)
    a.setDuration(duree)
    a.setStartValue(0.0)
    a.setEndValue(1.0)
    a.setEasingCurve(QEasingCurve.OutCubic)
    a.finished.connect(lambda: widget.setGraphicsEffect(None))
    a.start(QPropertyAnimation.DeleteWhenStopped)


def ouvrir_en_fondu(fenetre, glisse=8, duree=DUREE):
    """Fenêtre ou menu flottant : fondu, avec un léger glissement vers sa place."""
    arrivee = QPoint(fenetre.pos())

    def appliquer(v):
        fenetre.setWindowOpacity(v)
        if glisse:
            fenetre.move(arrivee.x(), arrivee.y() + round((1 - v) * glisse))

    appliquer(0.0)
    animer(fenetre, appliquer, duree=duree)
