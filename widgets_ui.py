"""Petits widgets du design 0.0.5 : interrupteur, jauge circulaire.

Tout est dessine avec QPainter, aux couleurs du theme (`theme.c`), sans image ni dependance.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QCheckBox, QWidget

from theme import c


class Interrupteur(QCheckBox):
    """Interrupteur (switch) : meme API qu'une case a cocher (isChecked, toggled, setChecked)."""

    def __init__(self, texte="", parent=None):
        super().__init__(texte, parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)

    def sizeHint(self):
        return QSize(44, 26)

    def minimumSizeHint(self):
        return self.sizeHint()

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        piste = QRectF(2, 3, 40, 20)
        actif = self.isChecked()
        survol = self.underMouse() and self.isEnabled()
        if actif:
            fond = c("#2f5fc0") if survol else c("#3a6fd8")
        else:
            fond = c("#b9bfc6") if survol else c("#d5d9de")
        if not self.isEnabled():
            fond = c("#e3e6ea") if not actif else c("#a9bfe9")
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(fond))
        p.drawRoundedRect(piste, 10, 10)
        if self.hasFocus():
            p.setPen(QPen(QColor(c("#1f4fb4")), 1.6))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(piste.adjusted(-2, -2, 2, 2), 12, 12)
        x = 32 if actif else 12
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(c("#ffffff")))
        p.drawEllipse(QPointF(x, 13), 8, 8)


class Jauge(QWidget):
    """Jauge circulaire : anneau de progression et texte centre (valeur + sous-titre)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(176, 176)
        self.valeur = "—"
        self.sous_titre = ""
        self.part = 0.0

    def regler(self, valeur, sous_titre, part):
        self.valeur = str(valeur)
        self.sous_titre = str(sous_titre)
        try:
            self.part = max(0.0, min(1.0, float(part)))
        except (TypeError, ValueError):
            self.part = 0.0
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(16, 16, self.width() - 32, self.height() - 32)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(c("#e3e6ea")), 9, Qt.SolidLine, Qt.RoundCap))
        p.drawEllipse(r)
        if self.part > 0:
            p.setPen(QPen(QColor(c("#3a6fd8")), 9, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(r, 90 * 16, int(-self.part * 360 * 16))
        police = QFont(self.font())
        police.setPixelSize(24)
        police.setBold(True)
        p.setFont(police)
        p.setPen(QColor(c("#1f1f1f")))
        centre = r.center().y()
        p.drawText(QRectF(0, centre - 32, self.width(), 38), Qt.AlignCenter, self.valeur)
        petite = QFont(self.font())
        petite.setPixelSize(11)
        p.setFont(petite)
        p.setPen(QColor(c("#686b6e")))
        p.drawText(
            QRectF(8, centre + 6, self.width() - 16, 30),
            Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap,
            self.sous_titre,
        )
