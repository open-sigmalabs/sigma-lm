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
        fond = theme.c("#ffffff")
        bord = theme.c("#e0e0e0")
        encre = theme.c("#1f1f1f")
        piste = theme.c("#f1f3f4")

        # Carte épurée, sans bordure si possible ou très légère
        carte = QRectF(0.5, 0.5, largeur - 1.0, hauteur - 1.0)
        p.setPen(QPen(QColor(bord), 1.0))
        p.setBrush(QColor(fond))
        p.drawRoundedRect(carte, 12.0, 12.0)

        marge = 20.0
        
        # État et Légende
        if self._legende:
            police = QFont(self.font())
            police.setPixelSize(14)
            police.setBold(False)
            p.setFont(police)
            p.setPen(QColor(encre))
            place = largeur - 2 * marge - 60.0
            texte = p.fontMetrics().elidedText(self._legende, Qt.ElideRight, int(place))
            p.drawText(
                QRectF(marge, 12.0, place, 24.0), int(Qt.AlignLeft | Qt.AlignVCenter), texte
            )

        # Pourcentage, plus discret
        pourcentage = int(round(100.0 * self._affiche / max(1, self._max - self._min)))
        pourcentage = max(0, min(100, pourcentage))
        couleur_pct = theme.c("#5f6368")
        police_pct = QFont(self.font())
        police_pct.setPixelSize(13)
        police_pct.setBold(False)
        p.setFont(police_pct)
        p.setPen(QColor(couleur_pct))
        p.drawText(
            QRectF(0.0, 12.0, largeur - marge, 24.0),
            int(Qt.AlignRight | Qt.AlignVCenter),
            f"{pourcentage}%",
        )

        # Barre de progression style Material 3
        barre_h = 4.0
        barre = QRectF(marge, hauteur - 24.0, largeur - 2.0 * marge, barre_h)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(piste))
        p.drawRoundedRect(barre, barre_h / 2, barre_h / 2)

        part = max(0.0, min(1.0, self._affiche / max(1, self._max - self._min)))
        if self._erreur:
            part = 0.0
        if self._termine:
            part = 1.0
            
        if part > 0.0 or self._actif:
            p.save()
            chemin = QPainterPath()
            chemin.addRoundedRect(barre, barre_h / 2, barre_h / 2)
            p.setClipPath(chemin)
            
            couleur_active = "#1a73e8" # Bleu Google par défaut
            if self._termine:
                couleur_active = "#1e8e3e" # Vert Google
            elif self._erreur:
                couleur_active = "#d93025" # Rouge Google
            
            p.setBrush(QColor(couleur_active))
            
            if self._actif and not self._termine and not self._erreur:
                # Animation de défilement style Google (indéterminé ou déterminé animé)
                largeur_piste = barre.width()
                w_anim = largeur_piste * 0.3
                x_anim = barre.left() - w_anim + (largeur_piste + w_anim) * self._phase
                p.drawRoundedRect(QRectF(x_anim, barre.top(), w_anim, barre_h), barre_h / 2, barre_h / 2)
                
                # Barre de fond pour le "déterminé"
                if part > 0.0:
                    p.setOpacity(0.3)
                    p.drawRect(QRectF(barre.left(), barre.top(), largeur_piste * part, barre_h))
                    p.setOpacity(1.0)
            else:
                p.drawRect(QRectF(barre.left(), barre.top(), barre.width() * part, barre_h))
                
            p.restore()
        p.end()
