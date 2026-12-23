"""Choisir une zone de l'ecran a la souris, pour la joindre a la question."""

from __future__ import annotations

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

LARGEUR_MAX = 1600


class Selection(QWidget):
    """L'ecran fige, assombri ; on trace un rectangle. Echap ou clic droit annule."""

    terminee = Signal(object)  # QPixmap, ou None si annule

    def __init__(self, ecran, image=None):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.image = image if image is not None else ecran.grabWindow(0)
        self.depart: QPoint | None = None
        self.zone = QRect()
        self._fini = False
        self.setGeometry(ecran.geometry())
        self.setCursor(Qt.CrossCursor)
        self.setAttribute(Qt.WA_DeleteOnClose)

    def paintEvent(self, _):
        p = QPainter(self)
        p.drawPixmap(self.rect(), self.image)
        p.fillRect(self.rect(), QColor(0, 0, 0, 110))
        if not self.zone.isEmpty():
            p.drawPixmap(self.zone, self.image, self._en_pixels(self.zone))
            p.setPen(QPen(QColor("#3a6fd8"), 2))
            p.drawRect(self.zone)
        p.setPen(QColor("white"))
        p.drawText(
            self.rect().adjusted(0, 24, 0, 0),
            Qt.AlignHCenter | Qt.AlignTop,
            "Trace la zone à joindre · Échap pour annuler",
        )

    def _en_pixels(self, zone: QRect) -> QRect:
        rx = self.image.width() / max(1, self.width())
        ry = self.image.height() / max(1, self.height())
        return QRect(
            round(zone.x() * rx),
            round(zone.y() * ry),
            round(zone.width() * rx),
            round(zone.height() * ry),
        )

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            self.finir(None)
            return
        self.depart = e.position().toPoint()

    def mouseMoveEvent(self, e):
        if self.depart is not None:
            self.zone = QRect(self.depart, e.position().toPoint()).normalized() & self.rect()
            self.update()

    def mouseReleaseEvent(self, e):
        if self.depart is None:
            return
        self.mouseMoveEvent(e)
        if self.zone.width() < 8 or self.zone.height() < 8:
            self.finir(None)
        else:
            self.finir(self.image.copy(self._en_pixels(self.zone)))

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.finir(None)

    def finir(self, resultat):
        if self._fini:
            return
        self._fini = True
        self.terminee.emit(resultat)
        self.close()


def en_data_url(image) -> str:
    """PNG encode en data URL, reduit si l'ecran est tres large."""
    if image.width() > LARGEUR_MAX:
        image = image.scaledToWidth(LARGEUR_MAX, Qt.SmoothTransformation)
    octets = QByteArray()
    tampon = QBuffer(octets)
    tampon.open(QIODevice.WriteOnly)
    image.save(tampon, "PNG")
    tampon.close()
    return "data:image/png;base64," + bytes(octets.toBase64()).decode("ascii")
