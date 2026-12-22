"""Couleurs, dimensions et petits widgets de la barre."""
import ctypes
import math
import sys
from PySide6.QtCore import (
    QAbstractNativeEventFilter,
    QPointF,
    QRectF,
    QVariantAnimation,
    Qt,
)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QLinearGradient,
    QRadialGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QPlainTextEdit,
)
from pathlib import (
    Path,
)

from chemins import DOSSIER_RESSOURCES
from theme import (
    SOMBRE,
    c,
)


LIGNES_MAX = 6  # hauteur maximale du champ de saisie


DOSSIER = DOSSIER_RESSOURCES  # images, polices, assets (dossier interne dans l'exe)


POLICE = "Segoe UI"


FOND = c("#ffffff")          # surfaces (cartes, champs)


FOND_PAGE = c("#f8f9fb")     # fond des fenetres : quasi blanc


BORD = c("#e3e6ea")


TEXTE = c("#1f1f1f")


DOUX = c("#686b6e")


GRIS = c("#f0f2f5")


BLEU = c("#3a6fd8")


BLEU_PALE = c("#e4ecfb")


ROUGE = c("#b3261e")


ROUGE_FOND = c("#fce8e6")


LARGEUR = 660          # largeur des cartes


MARGE = 18             # place pour l'ombre


H_BARRE = 72


ECART = 10


RAYON = 24             # arrondi des cartes
RAYON_PUCE = 20        # puces en pilule
TRAIT = 1.8            # epaisseur unique des icones de la barre

# palette Google (versions foncees sur fond clair, pour rester lisibles)
G_BLEU, G_ROUGE, G_JAUNE, G_VERT = (
    ("#4285f4", "#ea4335", "#fbbc05", "#34a853") if SOMBRE
    else ("#1a73e8", "#d93025", "#b06000", "#188038"))


def contour():
    """Bordure fine a faible opacite (sombre) ou gris clair (clair)."""
    return QColor(255, 255, 255, 22) if SOMBRE else QColor(BORD)


def ombre():
    return QColor(0, 0, 0, 7) if SOMBRE else QColor(20, 30, 60, 3)


H_MIN, H_MAX = 120, 540
H_ECOUTE = 400         # ecran d'ecoute (dictee)
H_PASTILLE = 36        # pastilles du document et de la skill joints


def degrade_google(r, phase=0.0, alpha=255):
    """Degrade bleu, vert, jaune, rouge qui se repete et glisse avec `phase`."""
    decalage = (phase * 60) % (2 * r.width())
    g = QLinearGradient(r.left() + decalage, r.top(), r.left() + decalage + r.width(), r.bottom())
    g.setSpread(QLinearGradient.ReflectSpread)
    for position, teinte in ((0.0, "#4285f4"), (0.45, "#4285f4"), (0.62, "#34a853"),
                             (0.8, "#fbbc05"), (1.0, "#ea4335")):
        couleur = QColor(teinte)
        couleur.setAlpha(alpha)
        g.setColorAt(position, couleur)
    return g


def halo(p, r, rayon, phase, force):
    """Lueur multicolore autour d'une carte, a peindre avant son fond."""
    p.save()
    p.setBrush(Qt.NoBrush)
    for largeur, alpha in ((22, 10), (16, 16), (11, 24), (7, 40), (3, 110)):
        a = int(alpha * force * (1.0 if SOMBRE else 0.7))
        p.setPen(QPen(QBrush(degrade_google(r, phase, min(255, a))), largeur))
        p.drawRoundedRect(r, rayon, rayon)
    p.restore()


def lueur(p, r, rayon):
    """Lueur bleue diffuse au bas d'une carte (fond de Gemini)."""
    forme = QPainterPath()
    forme.addRoundedRect(r.adjusted(1, 1, -1, -1), rayon, rayon)
    g = QRadialGradient(QPointF(r.center().x(), r.bottom()), r.width() * 0.6)
    bleu = QColor("#3565d8")
    bleu.setAlpha(75 if SOMBRE else 30)
    g.setColorAt(0.0, bleu)
    bleu.setAlpha(0)
    g.setColorAt(1.0, bleu)
    p.fillPath(forme, QBrush(g))


def aurore(p, r, rayon, phase, volume):
    """Vague lumineuse de l'ecran d'ecoute ; `volume` (0 a 1) la fait monter."""
    p.save()
    forme = QPainterPath()
    forme.addRoundedRect(r, rayon, rayon)
    p.setClipPath(forme)
    p.setPen(Qt.NoPen)
    for i, (teinte, x, large, haut, alpha) in enumerate((
            ("#1b4fd8", 0.50, 0.95, 0.56, 230), ("#4285f4", 0.22, 0.48, 0.42, 220),
            ("#4cc2ff", 0.46, 0.34, 0.34, 190), ("#8e7cf8", 0.80, 0.44, 0.46, 210))):
        onde = math.sin(phase * (0.9 + i * 0.23) + i * 1.9)
        cx = r.left() + r.width() * (x + 0.06 * math.cos(phase * 0.7 + i))
        ry = r.height() * haut * (0.78 + 0.14 * onde + 0.45 * volume)
        rx = r.width() * large
        p.save()
        p.translate(cx, r.bottom() - 40)
        p.scale(rx, ry)
        g = QRadialGradient(QPointF(0, 0), 1.0)
        couleur = QColor(teinte)
        for position, part in ((0.0, 1.0), (0.45, 0.6), (1.0, 0.0)):
            couleur.setAlpha(int(alpha * part))
            g.setColorAt(position, couleur)
        p.setBrush(QBrush(g))
        p.drawEllipse(QPointF(0, 0), 1.0, 1.0)
        p.restore()
    p.restore()


def arrondir(menu):
    """Fond transparent pour que les coins du menu soient vraiment ronds."""
    menu.setWindowFlag(Qt.FramelessWindowHint)
    menu.setWindowFlag(Qt.NoDropShadowWindowHint)
    menu.setAttribute(Qt.WA_TranslucentBackground)


def melange(a, b, t):
    a, b = QColor(a), QColor(b)
    return QColor.fromRgbF(
        a.redF() + (b.redF() - a.redF()) * t,
        a.greenF() + (b.greenF() - a.greenF()) * t,
        a.blueF() + (b.blueF() - a.blueF()) * t,
    )


class Bouton(QAbstractButton):
    """Bouton rond ou pilule, avec survol anime et effet d'appui."""

    def __init__(self, parent, icone, texte="", fond=GRIS, fond_survol=c("#e2e6ec"),
                 encre=DOUX, encre_survol=TEXTE):
        super().__init__(parent)
        self.icone = icone
        self.couleurs = (fond, fond_survol, encre, encre_survol)
        self.survol = 0.0
        self.rayon = None     # None : pilule
        self.teinte = None    # couleur d'accent de l'icone au repos
        self.setText(texte)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.anim = QVariantAnimation(self, duration=140)
        self.anim.valueChanged.connect(self.avancer)

    def setText(self, texte):
        super().setText(texte)
        if texte:
            self.setAccessibleName(texte)   # lecteur d'ecran : le texte du bouton

    def setToolTip(self, texte):
        super().setToolTip(texte)
        if not self.text():                 # bouton a icone seule : l'infobulle sert de nom
            self.setAccessibleName(texte.split("  (")[0])

    def avancer(self, v):
        self.survol = v
        self.update()

    def animer(self, cible):
        self.anim.stop()
        self.anim.setStartValue(float(self.survol))
        self.anim.setEndValue(float(cible))
        self.anim.start()

    def enterEvent(self, e):
        self.animer(1)

    def leaveEvent(self, e):
        self.animer(0)

    def paintEvent(self, e):
        fond, fond_s, encre, encre_s = self.couleurs
        t = self.survol if self.isEnabled() else 0
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.isDown():
            r.adjust(1.5, 1.5, -1.5, -1.5)
        p.setPen(Qt.NoPen)
        p.setBrush(melange(fond, fond_s, t))
        rayon = self.rayon or r.height() / 2
        p.drawRoundedRect(r, rayon, rayon)

        couleur = melange(encre, encre_s, t)
        c = r.center()
        if self.icone == "choix":            # selecteur : libelle puis chevron
            f = QFont(POLICE)
            f.setPixelSize(13)
            f.setWeight(QFont.DemiBold)
            p.setFont(f)
            p.setPen(couleur)
            p.drawText(r.adjusted(14, 0, -28, 0), Qt.AlignVCenter | Qt.AlignRight, self.text())
            p.setPen(QPen(couleur, TRAIT, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            x, y = r.right() - 16, c.y()
            p.drawLine(QPointF(x - 4, y - 2), QPointF(x, y + 2))
            p.drawLine(QPointF(x, y + 2), QPointF(x + 4, y - 2))
            return
        if self.text():
            c = QPointF(r.left() + 20, c.y())
            f = QFont(POLICE)
            f.setPixelSize(12 if "\n" in self.text() else 13)
            f.setWeight(QFont.DemiBold)
            p.setFont(f)
            p.setPen(couleur)
            if "\n" in self.text():
                p.drawText(r.adjusted(34, 2, -6, -2),
                           Qt.AlignVCenter | Qt.TextWordWrap, self.text())
            else:
                p.drawText(r.adjusted(34, 0, -8, 0), Qt.AlignVCenter, self.text())
        if self.teinte and self.isEnabled() and encre == DOUX:
            couleur = QColor(self.teinte)
        self.dessiner_icone(p, c, couleur)

    def dessiner_icone(self, p, c, couleur):
        x, y = c.x(), c.y()
        p.setPen(QPen(couleur, TRAIT, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        if self.icone == "image":          # cadre photo + montagne
            p.drawRoundedRect(QRectF(x - 8, y - 7, 16, 14), 2.5, 2.5)
            p.drawEllipse(QPointF(x - 3.5, y - 2.5), 1.2, 1.2)
            p.drawLine(QPointF(x - 6.5, y + 4), QPointF(x - 2.5, y + 0.5))
            p.drawLine(QPointF(x - 2.5, y + 0.5), QPointF(x + 1, y + 3.5))
            p.drawLine(QPointF(x + 1, y + 3.5), QPointF(x + 3.5, y + 1))
            p.drawLine(QPointF(x + 3.5, y + 1), QPointF(x + 6.5, y + 4))
        elif self.icone == "document":      # feuille + lignes
            p.drawRoundedRect(QRectF(x - 5.5, y - 8, 11, 16), 2, 2)
            p.drawLine(QPointF(x - 2.5, y - 3.5), QPointF(x + 2.5, y - 3.5))
            p.drawLine(QPointF(x - 2.5, y), QPointF(x + 2.5, y))
            p.drawLine(QPointF(x - 2.5, y + 3.5), QPointF(x + 0.5, y + 3.5))
        elif self.icone == "globe":         # cercle, equateur, meridien
            p.drawEllipse(QPointF(x, y), 8, 8)
            p.drawLine(QPointF(x - 8, y), QPointF(x + 8, y))
            p.drawEllipse(QPointF(x, y), 3.5, 8)
        elif self.icone == "envoyer":        # fleche vers le haut
            p.drawLine(QPointF(x, y + 7), QPointF(x, y - 7))
            p.drawLine(QPointF(x - 6, y - 1), QPointF(x, y - 7))
            p.drawLine(QPointF(x + 6, y - 1), QPointF(x, y - 7))
        elif self.icone == "pause":
            p.setPen(Qt.NoPen)
            p.setBrush(couleur)
            for dx in (-6, 2):
                p.drawRoundedRect(QRectF(x + dx, y - 7, 4, 14), 1.5, 1.5)
        elif self.icone == "reprendre":
            triangle = QPainterPath(QPointF(x - 4, y - 7))
            triangle.lineTo(x + 7, y)
            triangle.lineTo(x - 4, y + 7)
            triangle.closeSubpath()
            p.fillPath(triangle, couleur)
        elif self.icone == "stop":
            p.setPen(Qt.NoPen)
            p.setBrush(couleur)
            p.drawRoundedRect(QRectF(x - 6, y - 6, 12, 12), 3.5, 3.5)
        elif self.icone == "fermer":
            p.drawLine(QPointF(x - 5, y - 5), QPointF(x + 5, y + 5))
            p.drawLine(QPointF(x + 5, y - 5), QPointF(x - 5, y + 5))
        elif self.icone == "copier":
            p.drawRoundedRect(QRectF(x - 2, y - 2, 9, 9), 2.5, 2.5)
            chemin = QPainterPath(QPointF(x - 5, y + 3))
            chemin.lineTo(x - 5, y - 5)
            chemin.lineTo(x + 3, y - 5)
            p.drawPath(chemin)
        elif self.icone == "nouveau":      # plus
            p.drawLine(QPointF(x - 6, y), QPointF(x + 6, y))
            p.drawLine(QPointF(x, y - 6), QPointF(x, y + 6))
        elif self.icone == "resumer":
            for dy, fin in ((-5, 6), (0, 6), (5, 1)):
                p.drawLine(QPointF(x - 6, y + dy), QPointF(x + fin, y + dy))
        elif self.icone == "traduire":     # deux fleches opposees
            for dy, sens in ((-3, 1), (4, -1)):
                p.drawLine(QPointF(x - 6, y + dy), QPointF(x + 6, y + dy))
                for k in (-3, 3):
                    p.drawLine(QPointF(x + 6 * sens, y + dy),
                               QPointF(x + 3 * sens, y + dy + k))
        elif self.icone == "refaire":      # fleche circulaire
            p.drawArc(QRectF(x - 6, y - 6, 12, 12), 60 * 16, 290 * 16)
            p.drawLine(QPointF(x + 3, y - 5), QPointF(x + 7, y - 5))
            p.drawLine(QPointF(x + 3, y - 5), QPointF(x + 3, y - 9))
        elif self.icone == "micro":        # micro : capsule, arc, pied
            p.drawRoundedRect(QRectF(x - 3.5, y - 9, 7, 12), 3.5, 3.5)
            p.drawArc(QRectF(x - 7, y - 6, 14, 14), 200 * 16, 140 * 16)
            p.drawLine(QPointF(x, y + 8), QPointF(x, y + 11))
            p.drawLine(QPointF(x - 3, y + 11), QPointF(x + 3, y + 11))
        elif self.icone == "lire":         # haut-parleur et onde
            haut = QPainterPath(QPointF(x - 7, y - 3))
            for px, py in ((x - 3, y - 3), (x + 1, y - 7), (x + 1, y + 7), (x - 3, y + 3), (x - 7, y + 3)):
                haut.lineTo(px, py)
            haut.closeSubpath()
            p.drawPath(haut)
            p.drawArc(QRectF(x - 1, y - 5, 10, 10), -50 * 16, 100 * 16)
        elif self.icone == "ok":
            chemin = QPainterPath(QPointF(x - 6, y))
            chemin.lineTo(x - 2, y + 4)
            chemin.lineTo(x + 6, y - 5)
            p.drawPath(chemin)


class Saisie(QPlainTextEdit):
    """Champ multiligne : Entree envoie, Maj+Entree va a la ligne."""

    def __init__(self, parent, envoyer, rappeler, aide=None):
        super().__init__(parent)
        self.envoyer, self.rappeler, self.aide = envoyer, rappeler, aide
        self.setPlaceholderText("Demande à Sigma")
        self.setFrameShape(QFrame.NoFrame)
        self.setTabChangesFocus(True)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(2)
        self.setStyleSheet(c(
            "QPlainTextEdit { background: transparent; color: %s; "
            "font-size: 16px; selection-background-color: %s; "
            "selection-color: %s; }" % (TEXTE, BLEU_PALE, TEXTE)))

    def text(self):
        return self.toPlainText()

    def regler_discret(self, discret: bool):
        """Texte provisoire (dictee en cours) : couleur discrete ; sinon couleur normale."""
        encre = DOUX if discret else TEXTE
        self.setStyleSheet(c(
            "QPlainTextEdit { background: transparent; color: %s; "
            "font-size: 16px; selection-background-color: %s; "
            "selection-color: %s; }" % (encre, BLEU_PALE, encre)))

    def setText(self, texte):
        self.setPlainText(texte)
        self.moveCursor(self.textCursor().MoveOperation.End)

    def lignes(self):
        return max(1, int(self.document().size().height()))

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter):
            if e.modifiers() & Qt.ShiftModifier:
                self.insertPlainText("\n")
            else:
                self.envoyer()
        elif e.key() == Qt.Key_Up and not self.text():
            self.rappeler()
        elif e.text() == "?" and not self.text() and self.aide:
            self.aide()
        else:
            super().keyPressEvent(e)


class Raccourci(QAbstractNativeEventFilter):
    """Ctrl+Alt+G, valable dans toutes les applications (Windows)."""

    def __init__(self, action):
        super().__init__()
        self.action = action
        # MOD_ALT | MOD_CONTROL | MOD_NOREPEAT
        self.actif = sys.platform == "win32" and bool(
            ctypes.windll.user32.RegisterHotKey(None, 1, 0x4003, ord("G")))

    def nativeEventFilter(self, genre, message):
        if self.actif:
            from ctypes import wintypes
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == 0x0312 and msg.wParam == 1:  # WM_HOTKEY
                self.action()
                return True, 0
        return False, 0
