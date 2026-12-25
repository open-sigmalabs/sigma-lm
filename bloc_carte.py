"""Bloc de reponse « carte » : image statique native, sans QtWebEngine.

Le lieu est geocode et les tuiles sont telechargees en arriere-plan, puis
assemblees en une image affichee dans une carte arrondie. Un clic ouvre Google
Maps dans le navigateur (QDesktopServices).
"""

from __future__ import annotations
import journal

from PySide6.QtCore import QPointF, QRectF, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QWidget

import carte_statique
import en_fond
from theme import c

TEXTE = c("#1f1f1f")
DOUX = c("#686b6e")
CODE_ENTETE = c("#e9effb")
CODE_CORPS = c("#f3f7fd")
CODE_BORD = c("#dfe6f5")


class BlocCarte(QWidget):
    """Carte statique (image native) dans une carte arrondie, style BlocCode."""

    genre = "map"
    ENTETE = 36
    HAUTEUR_CORPS = 276

    def __init__(self, parent=None):
        super().__init__(parent)
        self.spec: dict = {}
        self.mode_satellite = False
        self.image = QPixmap()
        self.en_chargement = False
        self.erreur = ""
        self._jeton = 0
        self.setToolTip("Cliquez pour ouvrir dans Google Maps")
        self.etiquette = QLabel("Carte", self)
        self.etiquette.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.etiquette.setStyleSheet(
            c("color: #3c4043; font-size: 12px; font-weight: 600; background: transparent;")
        )
        self.b_couche = QPushButton("Satellite", self)
        self.b_couche.setCursor(Qt.PointingHandCursor)
        self.b_couche.setFocusPolicy(Qt.NoFocus)
        self.b_couche.setStyleSheet(
            c("""
            QPushButton { background: #ffffff; border: 1px solid #dde3ee;
                          border-radius: 13px; padding: 4px 12px;
                          color: #3c4043; font-size: 12px;
                          font-weight: 600; }
            QPushButton:hover { background: #f7f9fd; }
            QPushButton:pressed { background: #eef2fa; }
        """)
        )
        self.b_couche.clicked.connect(self.basculer_couche)

    # ------------------------------------------------------------- actions
    def ouvrir_maps(self):
        url = QUrl(self.spec.get("url", ""))
        if url.scheme() == "https" and url.host() == "www.google.com":
            QDesktopServices.openUrl(url)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.ouvrir_maps()
            return
        super().mousePressEvent(e)

    def signaler(self, message):
        """Remplace l'image par un panneau propre, dessine sans reseau."""
        self.erreur = message
        self.en_chargement = False
        self.image = QPixmap()
        self.setCursor(Qt.PointingHandCursor)
        self.b_couche.hide()
        self._ajuster_parent()
        self.update()

    def basculer_couche(self):
        self.mode_satellite = not self.mode_satellite
        self.b_couche.setText("Plan" if self.mode_satellite else "Satellite")
        if self.spec:
            self._charger()

    def _ajuster_parent(self):
        parent = self.parent()
        while parent is not None and not hasattr(parent, "ajuster"):
            parent = parent.parent()
        if parent is not None:
            try:
                parent.ajuster()
            except Exception as exc:
                journal.exception("bloc_carte_ajuster", exc)

    def _largeur_cible(self) -> int:
        parent = self.parent()
        while parent is not None and not hasattr(parent, "largeur"):
            parent = parent.parent()
        largeur = getattr(parent, "largeur", None) if parent is not None else None
        if isinstance(largeur, int) and largeur > 0:
            return max(320, min(560, largeur - 20))
        return max(320, min(560, (self.width() if self.width() > 40 else 500) - 20))

    def _charger(self):
        self._jeton += 1
        jeton = self._jeton
        self.en_chargement = True
        self.erreur = ""
        self.image = QPixmap()
        self.unsetCursor()
        self.b_couche.setText("Satellite" if not self.mode_satellite else "Plan")
        self.b_couche.show()
        self.update()
        spec = dict(self.spec)
        largeur = self._largeur_cible()
        hauteur = self.HAUTEUR_CORPS
        satellite = self.mode_satellite

        def travail():
            return carte_statique.charger_image(spec, largeur, hauteur, satellite)

        def fini(octets, erreur):
            if jeton != self._jeton:
                return
            self.en_chargement = False
            if erreur is not None:
                if isinstance(erreur, carte_statique.ErreurCarte):
                    self.signaler(str(erreur))
                else:
                    self.signaler("Service de localisation injoignable.")
                return
            image = QPixmap()
            if not octets or not image.loadFromData(octets):
                self.signaler("Fond de carte injoignable : vérifiez la connexion.")
                return
            self.image = image
            self.erreur = ""
            self.unsetCursor()
            self.update()
            self._ajuster_parent()

        en_fond.lancer(travail, fini, self)

    # ---------------------------------------------------------- contenu
    def maj(self, morceau, couleur=TEXTE):
        if morceau[1] == self.spec:
            return
        self.spec = morceau[1]
        self.mode_satellite = False
        self.erreur = ""
        self.image = QPixmap()
        genre = "Itinéraire" if self.spec.get("type") == "itineraire" else "Carte"
        titre = self.spec.get("titre", "")
        mode = self.spec.get("mode_libelle")
        if mode and mode != "Par défaut":
            self.etiquette.setText(f"{genre} · {titre} ({mode})")
        elif titre:
            self.etiquette.setText(f"{genre} · {titre}")
        else:
            self.etiquette.setText(genre)
        self.b_couche.setText("Satellite")
        self._charger()

    # ------------------------------------------------------------ dessin
    def hauteur(self, largeur):
        return self.ENTETE + (150 if self.erreur else self.HAUTEUR_CORPS + 14)

    def resizeEvent(self, e):
        self.etiquette.setGeometry(18, 0, max(100, self.width() - 120), self.ENTETE)
        self.b_couche.setGeometry(self.width() - 94, 6, 78, 26)

    def _corps(self) -> QRectF:
        return QRectF(
            10.0,
            self.ENTETE + 6.0,
            max(40.0, self.width() - 20.0),
            max(40.0, self.height() - self.ENTETE - 14.0),
        )

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        chemin = QPainterPath()
        chemin.addRoundedRect(r, 22, 22)
        p.setPen(QPen(QColor(CODE_BORD), 1))
        p.setBrush(QColor(CODE_CORPS))
        p.drawPath(chemin)

        p.save()
        p.setClipPath(chemin)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(CODE_ENTETE))
        p.drawRect(QRectF(r.left(), r.top(), r.width(), self.ENTETE))
        p.restore()

        if self.erreur:
            self._dessiner_panneau(p, r)
            return
        corps = self._corps()
        if not self.image.isNull():
            p.save()
            rond = QPainterPath()
            rond.addRoundedRect(corps, 14.0, 14.0)
            p.setClipPath(rond)
            p.drawPixmap(corps.toRect(), self.image)
            p.restore()
        else:
            police = QFont(QApplication.font())
            police.setPixelSize(12)
            p.setFont(police)
            p.setPen(QColor(DOUX))
            p.drawText(corps, int(Qt.AlignCenter), "Chargement de la carte…")
        p.end()

    def _dessiner_panneau(self, p, r):
        centre = r.center().x()
        haut = self.ENTETE + 22
        repere = QPainterPath(QPointF(centre, haut + 36))
        repere.cubicTo(centre - 6, haut + 26, centre - 15, haut + 22, centre - 15, haut + 13)
        repere.cubicTo(centre - 15, haut - 5, centre + 15, haut - 5, centre + 15, haut + 13)
        repere.cubicTo(centre + 15, haut + 22, centre + 6, haut + 26, centre, haut + 36)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#d93025"))
        p.drawPath(repere)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QPointF(centre, haut + 13), 5, 5)
        police = QFont(QApplication.font())
        police.setPixelSize(13)
        p.setFont(police)
        p.setPen(QColor(TEXTE))
        p.drawText(
            QRectF(r.left() + 14, haut + 46, r.width() - 28, 20), Qt.AlignCenter, self.erreur
        )
        p.setPen(QColor(DOUX))
        p.drawText(
            QRectF(r.left() + 14, haut + 66, r.width() - 28, 20),
            Qt.AlignCenter,
            "Cliquez ici pour l'afficher dans Google Maps.",
        )
