"""Barre de progression animee pour le telechargement d'un modele.

Style Google : carte arrondie, barre a quatre couleurs, reflet qui defile,
spinner a quatre couleurs et pourcentage. Utilisee dans l'accueil guide.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

import theme

COULEURS_GOOGLE = ("#4285f4", "#ea4335", "#fbbc05", "#34a853")


class BarreGoogle(QWidget):
    """Barre de progression animee (0 a 100) avec spinner et reflet."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._min = 0
        self._max = 100
        self._cible = 0.0
        self._affiche = 0.0
        self._actif = False
        self._termine = False
        self._erreur = False
        self._phase = 0.0
        self._legende = ""
        self.setFixedHeight(76)
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._animer)

    # ------------------------------------------------------------- API publique
    def setRange(self, mini: int, maxi: int) -> None:
        self._min = int(mini)
        self._max = int(maxi) if maxi > mini else 100
        self.update()

    def setValue(self, valeur) -> None:
        self._cible = max(float(self._min), min(float(self._max), float(valeur)))
        self._lancer()

    def value(self) -> int:
        return int(round(self._cible))

    def setActif(self, actif: bool) -> None:
        self._actif = bool(actif)
        if self._actif:
            self._termine = False
            self._erreur = False
        self._lancer()

    def setTermine(self, ok: bool = True) -> None:
        self._actif = False
        self._termine = bool(ok)
        if ok:
            self._cible = float(self._max)
        self._lancer()

    def setErreur(self, oui: bool = True) -> None:
        self._actif = False
        self._erreur = bool(oui)
        if oui:
            self._termine = False
        self.update()

    def setLegende(self, texte: str) -> None:
        self._legende = str(texte or "")
        self.update()

    def reinitialiser(self) -> None:
        self._cible = 0.0
        self._affiche = 0.0
        self._actif = False
        self._termine = False
        self._erreur = False
        self._legende = ""
        self._phase = 0.0
        self.update()

    # ------------------------------------------------------------ animation
    def _lancer(self) -> None:
        if not self._timer.isActive() and self.isVisible():
            self._timer.start()
        self.update()

    def _animer(self) -> None:
        self._phase = (self._phase + 0.045) % 1.0
        ecart = self._cible - self._affiche
        if abs(ecart) < 0.05:
            self._affiche = self._cible
        else:
            self._affiche += ecart * 0.18
        if not self._actif and abs(self._cible - self._affiche) < 0.05:
            self._timer.stop()
        self.update()

    def showEvent(self, e):
        super().showEvent(e)
        if self._actif or abs(self._cible - self._affiche) >= 0.05:
            self._timer.start()

    def hideEvent(self, e):
        super().hideEvent(e)
        self._timer.stop()

    # -------------------------------------------------------------- dessin
    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        largeur = float(self.width())
        hauteur = float(self.height())
        fond = theme.c("#f7f9fd")
        bord = theme.c("#e3e6ea")
        encre = theme.c("#1f1f1f")
        piste = theme.c("#e3e6ea")

        # Carte arrondie, style Google.
        carte = QRectF(0.5, 0.5, largeur - 1.0, hauteur - 1.0)
        p.setPen(QPen(QColor(bord), 1.0))
        p.setBrush(QColor(fond))
        p.drawRoundedRect(carte, 18.0, 18.0)

        marge = 16.0
        # Spinner ou pastille d'etat, en haut a gauche.
        cx, cy = marge + 10.0, 25.0
        p.setPen(Qt.NoPen)
        if self._termine:
            p.setBrush(QColor("#34a853"))
            p.drawEllipse(QPointF(cx, cy), 10.0, 10.0)
            p.setPen(QPen(QColor("#ffffff"), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            chemin = QPainterPath(QPointF(cx - 4.6, cy + 0.2))
            chemin.lineTo(cx - 1.2, cy + 3.4)
            chemin.lineTo(cx + 4.8, cy - 3.2)
            p.setBrush(Qt.NoBrush)
            p.drawPath(chemin)
        elif self._erreur:
            p.setBrush(QColor("#ea4335"))
            p.drawEllipse(QPointF(cx, cy), 10.0, 10.0)
            p.setPen(QPen(QColor("#ffffff"), 2.2, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(cx - 4.0, cy - 4.0), QPointF(cx + 4.0, cy + 4.0))
            p.drawLine(QPointF(cx + 4.0, cy - 4.0), QPointF(cx - 4.0, cy + 4.0))
        else:
            # Anneau a quatre arcs Google qui tourne.
            rect = QRectF(cx - 9.0, cy - 9.0, 18.0, 18.0)
            depart = -90.0 + self._phase * 360.0
            p.setBrush(Qt.NoBrush)
            for i, couleur in enumerate(COULEURS_GOOGLE):
                p.setPen(QPen(QColor(couleur), 3.0, Qt.SolidLine, Qt.RoundCap))
                p.drawArc(rect, int((depart + i * 90.0) * 16), int(74.0 * 16))

        # Pourcentage, a droite.
        pourcentage = int(round(100.0 * self._affiche / max(1, self._max - self._min)))
        pourcentage = max(0, min(100, pourcentage))
        couleur_pct = (
            "#34a853"
            if self._termine
            else "#ea4335"
            if self._erreur
            else "#8ab4f8"
            if theme.SOMBRE
            else "#1a73e8"
        )
        police_pct = QFont(self.font())
        police_pct.setPixelSize(22)
        police_pct.setBold(True)
        p.setFont(police_pct)
        p.setPen(QColor(couleur_pct))
        p.drawText(
            QRectF(0.0, 10.0, largeur - marge, 30.0),
            int(Qt.AlignRight | Qt.AlignVCenter),
            f"{pourcentage} %",
        )

        # Legende, a cote du spinner.
        if self._legende:
            police = QFont(self.font())
            police.setPixelSize(13)
            police.setBold(True)
            p.setFont(police)
            p.setPen(QColor(encre))
            place = max(0.0, largeur - marge - 28.0 - 78.0)
            texte = p.fontMetrics().elidedText(self._legende, Qt.ElideRight, int(place))
            p.drawText(
                QRectF(marge + 28.0, 12.0, place, 26.0), int(Qt.AlignLeft | Qt.AlignVCenter), texte
            )

        # Barre : piste arrondie puis remplissage.
        barre = QRectF(marge, hauteur - 22.0, largeur - 2.0 * marge, 8.0)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(piste))
        p.drawRoundedRect(barre, 4.0, 4.0)

        part = max(0.0, min(1.0, self._affiche / max(1, self._max - self._min)))
        if self._erreur:
            part = 0.0
        if self._termine:
            part = 1.0
        if part > 0.0:
            p.save()
            chemin = QPainterPath()
            chemin.addRoundedRect(barre, 4.0, 4.0)
            p.setClipPath(chemin)
            if self._termine:
                degrade = QLinearGradient(barre.left(), 0.0, barre.right(), 0.0)
                degrade.setColorAt(0.0, QColor("#34a853"))
                degrade.setColorAt(1.0, QColor("#188038"))
            else:
                degrade = QLinearGradient(barre.left(), 0.0, barre.right(), 0.0)
                degrade.setColorAt(0.0, QColor(COULEURS_GOOGLE[0]))
                degrade.setColorAt(0.35, QColor(COULEURS_GOOGLE[1]))
                degrade.setColorAt(0.68, QColor(COULEURS_GOOGLE[2]))
                degrade.setColorAt(1.0, QColor(COULEURS_GOOGLE[3]))
            p.fillRect(
                QRectF(barre.left(), barre.top(), barre.width() * part, barre.height()), degrade
            )
            # Reflet lumineux qui defile pendant le telechargement.
            if self._actif:
                largeur_reflet = max(36.0, barre.width() * 0.16)
                course = barre.width() * part
                x_reflet = barre.left() - largeur_reflet + (course + largeur_reflet) * self._phase
                reflet = QLinearGradient(x_reflet, 0.0, x_reflet + largeur_reflet, 0.0)
                reflet.setColorAt(0.0, QColor(255, 255, 255, 0))
                reflet.setColorAt(0.5, QColor(255, 255, 255, 150))
                reflet.setColorAt(1.0, QColor(255, 255, 255, 0))
                p.fillRect(QRectF(x_reflet, barre.top(), largeur_reflet, barre.height()), reflet)
            p.restore()
        p.end()
