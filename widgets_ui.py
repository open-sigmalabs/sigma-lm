"""Petits widgets du design 0.0.5 : interrupteur, jauge circulaire.

Tout est dessine avec QPainter, aux couleurs du theme (`theme.c`), sans image ni dependance.
"""

from __future__ import annotations

import math
import re
import time

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QCheckBox, QSizePolicy, QWidget

import langue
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


ETAPES_DEMARRAGE = (
    "Compte et abonnement",
    "Machine GPU T4",
    "Noyau Python",
    "Installation de llama.cpp",
    "Téléchargement du modèle",
    "Chargement sur le GPU",
    "Test et chiffrement",
)


class EtapesDemarrage(QWidget):
    """Liste animee des etapes du demarrage Colab : faites, en cours, a venir."""

    LIGNE, ENTETE = 36, 30

    def __init__(self, parent=None):
        super().__init__(parent)
        self.courante = 0
        self.en_cours = False
        self.echec = False
        self.detail = ""
        self.part = None  # avancement du telechargement (0 a 1), si connu
        self._debut = self._fin = self._depuis = 0.0
        self._horloge = QTimer(self, interval=30, timeout=self.update)
        self.setFixedHeight(self.ENTETE + self.LIGNE * len(ETAPES_DEMARRAGE) + 4)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def demarrer(self):
        self.courante, self.detail, self.part = 0, "", None
        self.en_cours, self.echec = True, False
        self._debut = self._depuis = time.monotonic()
        self.setAccessibleName(langue.t(ETAPES_DEMARRAGE[0]))
        self.show()
        self._horloge.start()

    def aller(self, numero):
        """Avance a l'etape `numero` ; on ne revient jamais en arriere."""
        if self.en_cours and self.courante < numero < len(ETAPES_DEMARRAGE):
            self.courante, self.detail, self.part = numero, "", None
            self._depuis = time.monotonic()
            self.setAccessibleName(langue.t(ETAPES_DEMARRAGE[numero]))
            self.update()

    def informer(self, texte):
        self.detail = str(texte).splitlines()[0] if texte else ""
        trouve = re.search(r"\((\d+) %\)", self.detail)
        self.part = int(trouve.group(1)) / 100 if trouve else None
        self.update()

    def terminer(self, reussi):
        if not self.en_cours:
            return
        self.en_cours, self.echec = False, not reussi
        self._fin = self._depuis = time.monotonic()
        if reussi:
            self.courante = len(ETAPES_DEMARRAGE)
        # la derniere coche finit son apparition avant l'arret de l'horloge
        QTimer.singleShot(600, self._arreter_horloge)
        self.update()

    def _arreter_horloge(self):
        if not self.en_cours:
            self._horloge.stop()
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        maintenant = time.monotonic()
        total = len(ETAPES_DEMARRAGE)
        secondes = int((maintenant if self.en_cours else self._fin) - self._debut)
        police = QFont(self.font())
        police.setPixelSize(12)
        police.setWeight(QFont.DemiBold)
        p.setFont(police)
        p.setPen(QColor(c("#1f1f1f")))
        numero = min(self.courante + 1, total)
        titre = langue.t("Étape {n} sur {total}").format(n=numero, total=total)
        p.drawText(QRectF(2, 0, self.width() / 2, 20), Qt.AlignVCenter, titre)
        p.setPen(QColor(c("#686b6e")))
        duree = f"{secondes // 60}:{secondes % 60:02d}"
        p.drawText(QRectF(0, 0, self.width() - 2, 20), Qt.AlignRight | Qt.AlignVCenter, duree)

        for i, nom in enumerate(ETAPES_DEMARRAGE):
            y = self.ENTETE + i * self.LIGNE
            centre = QPointF(13, y + 12)
            fait = i < self.courante
            actif = i == self.courante and (self.en_cours or self.echec)
            if i < total - 1:  # trait vers l'etape suivante
                p.setPen(QPen(QColor(c("#137333" if fait else "#d5d9de")), 2))
                p.drawLine(QPointF(13, y + 23), QPointF(13, y + self.LIGNE + 1))
            if fait:
                anime = (
                    min(1.0, (maintenant - self._depuis) / 0.35) if i == self.courante - 1 else 1
                )
                rayon = 10 * (1 + 0.25 * math.sin(math.pi * anime))
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(c("#e6f4ea")))
                p.drawEllipse(centre, rayon, rayon)
                p.setPen(QPen(QColor(c("#137333")), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawPolyline(
                    [centre + QPointF(-4, 0), centre + QPointF(-1, 3), centre + QPointF(5, -3)]
                )
            elif actif and self.echec:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(c("#fce8e6")))
                p.drawEllipse(centre, 10, 10)
                p.setPen(QPen(QColor(c("#b3261e")), 2, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(centre + QPointF(-3.5, -3.5), centre + QPointF(3.5, 3.5))
                p.drawLine(centre + QPointF(-3.5, 3.5), centre + QPointF(3.5, -3.5))
            elif actif:
                onde = (maintenant * 0.9) % 1
                halo = QColor(c("#3a6fd8"))
                halo.setAlphaF(0.28 * (1 - onde))
                p.setPen(Qt.NoPen)
                p.setBrush(halo)
                p.drawEllipse(centre, 8 + 6 * onde, 8 + 6 * onde)
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(c("#d5d9de")), 2.5))
                p.drawEllipse(centre, 9, 9)
                p.setPen(QPen(QColor(c("#3a6fd8")), 2.5, Qt.SolidLine, Qt.RoundCap))
                arc = QRectF(centre.x() - 9, centre.y() - 9, 18, 18)
                p.drawArc(arc, int(-maintenant * 300 % 360) * 16, 100 * 16)
            else:
                p.setPen(QPen(QColor(c("#d5d9de")), 2))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(centre, 8, 8)

            police.setPixelSize(13)
            police.setWeight(QFont.DemiBold if actif else QFont.Normal)
            p.setFont(police)
            couleur = (
                "#b3261e" if actif and self.echec else "#1f1f1f" if actif or fait else "#686b6e"
            )
            p.setPen(QColor(c(couleur)))
            zone = QRectF(34, y + 3, self.width() - 36, 18)
            p.drawText(zone, Qt.AlignVCenter, langue.t(nom))
            if actif and self.detail and not self.echec:
                police.setPixelSize(11)
                police.setWeight(QFont.Normal)
                p.setFont(police)
                p.setPen(QColor(c("#686b6e")))
                # « Téléchargement du modèle : 5 Go » : le titre est deja au-dessus
                detail = langue.t(self.detail).removeprefix(langue.t(nom)).lstrip(" :")
                texte = p.fontMetrics().elidedText(detail, Qt.ElideRight, self.width() - 36)
                p.drawText(QRectF(34, y + 19, self.width() - 36, 14), Qt.AlignVCenter, texte)
                if self.part is not None:
                    fond = QRectF(34, y + 33, self.width() - 36, 3)
                    p.setPen(Qt.NoPen)
                    p.setBrush(QColor(c("#d5d9de")))
                    p.drawRoundedRect(fond, 1.5, 1.5)
                    fond.setWidth(fond.width() * min(1.0, self.part))
                    p.setBrush(QColor(c("#3a6fd8")))
                    p.drawRoundedRect(fond, 1.5, 1.5)
