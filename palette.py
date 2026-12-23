"""Palette de commandes : taper « / » liste les commandes, filtrees a la frappe.

La fenetre ne prend jamais le focus : le champ de saisie garde le clavier et lui
transmet les touches (voir `touche`).
"""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QApplication, QWidget

import langue
from design import RAYON_M, RAYON_S, ombre_portee
from interface import BLEU, DOUX, FOND, GRIS, POLICE, TEXTE, contour

COMMANDES = (
    ("/web", "Forcer une recherche sur le web"),
    ("/local", "Cette question reste sur la machine"),
    ("/image", "Créer une image à partir d'une description"),
    ("/mode", "Voir ou changer de mode"),
    ("/skill", "Choisir ou lister les skills"),
    ("/lecon", "Proposer une leçon à retenir"),
    ("/lecons", "Gérer les leçons"),
    ("/mcp", "Outils MCP connectés"),
    ("/reseau", "Voir ce qui est sorti de la machine"),
    ("/fichiers", "Mode coding : lister les fichiers"),
    ("/lire", "Mode coding : lire un fichier"),
    ("/ecrire", "Mode coding : enregistrer le code"),
)

LIGNE, VISIBLES, LARGEUR_PALETTE, BORD_INT, BORD_EXT = 34, 12, 420, 8, 16


def filtrer(texte: str):
    """Commandes commencant par `texte` ; vide des qu'un argument est saisi."""
    if not texte.startswith("/") or any(car.isspace() for car in texte):
        return []
    debut = texte.lower()
    return [(nom, aide) for nom, aide in COMMANDES if nom.startswith(debut)]


class PaletteCommandes(QWidget):
    def __init__(self, champ):
        super().__init__(
            champ.window(),
            Qt.Tool
            | Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.WindowDoesNotAcceptFocus
            | Qt.NoDropShadowWindowHint,
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFocusPolicy(Qt.NoFocus)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(langue.t("Commandes"))
        self.champ = champ
        self.lignes = []
        self.choix = 0
        self.premiere = 0

    # ---------- etat ----------
    def actualiser(self):
        self.lignes = filtrer(self.champ.toPlainText())
        self.choix = self.premiere = 0
        if not self.lignes or not self.champ.isVisible():
            self.hide()
            return
        n = min(VISIBLES, len(self.lignes))
        marge = 2 * (BORD_INT + BORD_EXT)
        self.setFixedSize(LARGEUR_PALETTE + 2 * BORD_EXT, n * LIGNE + marge)
        self.placer()
        self.show()
        self.update()

    def placer(self):
        fenetre = self.champ.window()
        coin = self.champ.mapToGlobal(self.champ.rect().topLeft())
        ecran = (QApplication.screenAt(coin) or QApplication.primaryScreen()).availableGeometry()
        y = fenetre.y() - self.height() + BORD_EXT
        if y < ecran.top():
            y = fenetre.y() + fenetre.height() - BORD_EXT
        self.move(coin.x() - BORD_EXT - BORD_INT, y)

    def deplacer_choix(self, pas):
        self.choix = (self.choix + pas) % len(self.lignes)
        self.premiere = min(self.choix, max(self.premiere, self.choix - VISIBLES + 1))
        self.update()

    def valider(self):
        nom = self.lignes[self.choix][0]
        self.champ.setText(nom + " ")
        self.hide()

    def touche(self, e) -> bool:
        """Vrai si la touche est consommee par la palette."""
        if not self.isVisible():
            return False
        cle = e.key()
        if cle in (Qt.Key_Up, Qt.Key_Down):
            self.deplacer_choix(1 if cle == Qt.Key_Down else -1)
        elif cle == Qt.Key_Tab:
            self.valider()
        elif cle in (Qt.Key_Return, Qt.Key_Enter) and not e.modifiers() & Qt.ShiftModifier:
            if self.champ.toPlainText().lower() == self.lignes[self.choix][0]:
                self.hide()  # commande deja complete : Entree l'envoie
                return False
            self.valider()
        else:
            return False
        return True

    # ---------- souris et dessin ----------
    def _rang(self, y):
        i = int((y - BORD_EXT - BORD_INT) // LIGNE) + self.premiere
        return i if self.premiere <= i < min(len(self.lignes), self.premiere + VISIBLES) else None

    def mouseMoveEvent(self, e):
        i = self._rang(e.position().y())
        if i is not None and i != self.choix:
            self.choix = i
            self.update()

    def mousePressEvent(self, e):
        i = self._rang(e.position().y())
        if i is not None:
            self.choix = i
            self.valider()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cadre = QRectF(self.rect()).adjusted(BORD_EXT, BORD_EXT, -BORD_EXT, -BORD_EXT)
        ombre_portee(p, cadre, RAYON_M)
        p.setPen(QPen(contour(), 1))
        p.setBrush(QColor(FOND))
        p.drawRoundedRect(cadre, RAYON_M, RAYON_M)
        police = QFont(POLICE)
        police.setPixelSize(13)
        fin = min(len(self.lignes), self.premiere + VISIBLES)
        for rang, i in enumerate(range(self.premiere, fin)):
            nom, aide = self.lignes[i]
            r = QRectF(
                cadre.left() + BORD_INT,
                cadre.top() + BORD_INT + rang * LIGNE,
                cadre.width() - 2 * BORD_INT,
                LIGNE,
            )
            if i == self.choix:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(GRIS))
                p.drawRoundedRect(r, RAYON_S, RAYON_S)
            police.setWeight(QFont.DemiBold)
            p.setFont(police)
            p.setPen(QColor(BLEU if i == self.choix else TEXTE))
            p.drawText(r.adjusted(12, 0, 0, 0), Qt.AlignVCenter, nom)
            police.setWeight(QFont.Normal)
            p.setFont(police)
            p.setPen(QColor(DOUX))
            zone = r.adjusted(104, 0, -10, 0)
            p.drawText(
                zone,
                Qt.AlignVCenter,
                p.fontMetrics().elidedText(langue.t(aide), Qt.ElideRight, int(zone.width())),
            )
