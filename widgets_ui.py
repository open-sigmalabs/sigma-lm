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
    """Debit par minute : valeur en grand, puis une case par appel autorise."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(80)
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
        self.setAccessibleName(f"{self.valeur} {self.sous_titre}")
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        restant, _sep, limite = self.valeur.partition(" / ")

        grande = QFont(self.font())
        grande.setPixelSize(40)
        grande.setBold(True)
        p.setFont(grande)
        p.setPen(QColor(c("#1f1f1f")))
        p.drawText(QRectF(0, 0, self.width(), 48), Qt.AlignLeft | Qt.AlignBottom, restant)
        x = p.fontMetrics().horizontalAdvance(restant) + 8

        petite = QFont(self.font())
        petite.setPixelSize(13)
        p.setFont(petite)
        p.setPen(QColor(c("#686b6e")))
        suite = f"/ {limite}  {self.sous_titre}" if limite else self.sous_titre
        p.drawText(QRectF(x, 0, self.width() - x, 40), Qt.AlignLeft | Qt.AlignBottom, suite)

        cases = int(limite) if limite.isdigit() and 0 < int(limite) <= 60 else 1
        ecart = 4 if cases > 1 else 0
        large = (self.width() - ecart * (cases - 1)) / cases
        pleines = self.part * cases
        p.setPen(Qt.NoPen)
        for i in range(cases):
            case = QRectF(i * (large + ecart), 60, large, 16)
            p.setBrush(QColor(c("#d5d9de")))
            p.drawRoundedRect(case, 3, 3)
            rempli = max(0.0, min(1.0, pleines - i))
            if rempli:
                p.setBrush(QColor(c("#3a6fd8")))
                p.drawRoundedRect(QRectF(case.left(), 60, large * rempli, 16), 3, 3)
