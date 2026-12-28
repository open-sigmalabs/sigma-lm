"""Couleurs, dimensions et petits widgets de la barre."""

import ctypes
import math
import sys
import transitions
from PySide6.QtCore import (
    QAbstractNativeEventFilter,
    QEvent,
    QPointF,
    QRectF,
    QVariantAnimation,
    Qt,
    QPoint,
    Signal,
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
    QApplication,
    QPushButton,
    QVBoxLayout,
)

from chemins import DOSSIER_RESSOURCES
import langue
from design import RAYON_L, RAYON_M
from theme import (
    SOMBRE,
    c,
)


LIGNES_MAX = 6  # hauteur maximale du champ de saisie


DOSSIER = DOSSIER_RESSOURCES  # images, polices, assets (dossier interne dans l'exe)


POLICE = "Segoe UI"


FOND = c("#ffffff")  # surfaces (cartes, champs)


FOND_PAGE = c("#f8f9fb")  # fond des fenetres : quasi blanc


BORD = c("#e3e6ea")


TEXTE = c("#1f1f1f")


DOUX = c("#686b6e")


GRIS = c("#f0f2f5")


BLEU = c("#3a6fd8")


BLEU_PALE = c("#e4ecfb")


ROUGE = c("#b3261e")


ROUGE_FOND = c("#fce8e6")


LARGEUR = 660  # largeur des cartes


MARGE = 18  # place pour l'ombre


H_BARRE = 72


ECART = 8


RAYON = RAYON_L  # arrondi des cartes
RAYON_PUCE = 18  # puces en pilule
TRAIT = 1.8  # epaisseur unique des icones de la barre

# palette Google (versions foncees sur fond clair, pour rester lisibles)
G_BLEU, G_ROUGE, G_JAUNE, G_VERT = (
    ("#4285f4", "#ea4335", "#fbbc05", "#34a853")
    if SOMBRE
    else ("#1a73e8", "#d93025", "#b06000", "#188038")
)


def contour():
    """Bordure fine a faible opacite (sombre) ou gris clair (clair)."""
    return QColor(255, 255, 255, 22) if SOMBRE else QColor(BORD)


def ombre():
    return QColor(0, 0, 0, 7) if SOMBRE else QColor(20, 30, 60, 3)


H_MIN, H_MAX = 120, 540
H_ECOUTE = 400  # ecran d'ecoute (dictee)
H_IMAGE = 450  # carte pendant la creation d'une image
H_PASTILLE = 36  # pastilles du document et de la skill joints


def degrade_google(r, phase=0.0, alpha=255):
    """Degrade bleu, vert, jaune, rouge qui se repete et glisse avec `phase`."""
    decalage = (phase * 60) % (2 * r.width())
    g = QLinearGradient(r.left() + decalage, r.top(), r.left() + decalage + r.width(), r.bottom())
    g.setSpread(QLinearGradient.ReflectSpread)
    for position, teinte in (
        (0.0, "#3a6fd8"),
        (0.45, "#4285f4"),
        (0.75, "#7aa7ff"),
        (1.0, "#8b7cf6"),
    ):
        couleur = QColor(teinte)
        couleur.setAlpha(alpha)
        g.setColorAt(position, couleur)
    return g


def halo(p, r, rayon, phase, force):
    """Lueur multicolore autour d'une carte, a peindre avant son fond."""
    p.save()
    p.setBrush(Qt.NoBrush)
    for largeur, alpha in ((12, 10), (7, 22), (3, 80)):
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
    for i, (teinte, x, large, haut, alpha) in enumerate(
        (
            ("#1b4fd8", 0.50, 0.95, 0.56, 230),
            ("#4285f4", 0.22, 0.48, 0.42, 220),
            ("#4cc2ff", 0.46, 0.34, 0.34, 190),
            ("#8e7cf8", 0.80, 0.44, 0.46, 210),
        )
    ):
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


def trois_points(p, origine, phase):
    """Trois petits points dentelés bleutés qui ondulent pendant la génération."""
    p.save()
    p.setPen(Qt.NoPen)
    for i in range(3):
        vague = math.sin(phase * 1.7 - i * 0.85)
        centre = QPointF(origine.x() + i * 13, origine.y() - 4 * max(0.0, vague))
        couleur = QColor("#8ba3d4" if SOMBRE else "#5b74a8")
        couleur.setAlphaF(0.5 + 0.5 * max(0.0, vague))
        forme = QPainterPath()
        forme.setFillRule(Qt.WindingFill)
        forme.addEllipse(centre, 3.2, 3.2)
        for k in range(6):
            angle = math.tau * k / 6 + phase * 0.5
            forme.addEllipse(
                QPointF(centre.x() + 3 * math.cos(angle), centre.y() + 3 * math.sin(angle)),
                1.6,
                1.6,
            )
        p.fillPath(forme, couleur)
    p.restore()


PHRASES_IMAGE = (
    (0, "Je lis ta description…"),
    (3, "Je pose les formes et les couleurs…"),
    (9, "J'ajoute les détails…"),
    (20, "Encore un instant…"),
)


def phrase_image(ecoule):
    """Phrase d'attente selon le temps ecoule (le service ne donne pas d'avancement)."""
    return [phrase for seuil, phrase in PHRASES_IMAGE if ecoule >= seuil][-1]


def trame_image(p, r, phase, ecoule=0.0):
    """Carre « image en cours » : une mosaique qui s'affine sous des halos en mouvement."""
    p.save()
    forme = QPainterPath()
    forme.addRoundedRect(r, 20, 20)
    p.setClipPath(forme, Qt.IntersectClip)
    p.fillRect(r, QColor("#141418"))
    netteté = 1 - math.exp(-ecoule / 9)  # tend vers 1 sans jamais annoncer la fin
    halos = [
        (
            0.5 + 0.34 * math.sin(phase * 0.11 * (1 + i * 0.3) + i * 2.1),
            0.5 + 0.34 * math.cos(phase * 0.09 * (1 + i * 0.4) + i * 1.3),
            QColor(teinte),
        )
        for i, teinte in enumerate(("#3a6fd8", "#8b7cf6", "#ff6fae", "#4fdc8a", "#f4d35e"))
    ]
    # mosaique : grosses cases au debut, puis de plus en plus fines
    cases = 7 + int(netteté * 17)
    cote = r.width() / cases
    p.setPen(Qt.NoPen)
    for j in range(cases):
        for i in range(cases):
            u, v = (i + 0.5) / cases, (j + 0.5) / cases
            rouge = vert = bleu = poids = 0.0
            for x, y, teinte in halos:
                w = math.exp(-((u - x) ** 2 + (v - y) ** 2) / 0.045)
                rouge += w * teinte.red()
                vert += w * teinte.green()
                bleu += w * teinte.blue()
                poids += w
            grain = math.sin(i * 12.9 + j * 78.2 + phase * 0.8)
            force = min(1.0, poids) * (0.72 + 0.28 * grain * (1 - 0.7 * netteté))
            couleur = QColor(*(int(k / max(poids, 1e-6)) for k in (rouge, vert, bleu)))
            couleur.setAlphaF(max(0.04, min(0.9, 0.85 * force)))
            p.setBrush(couleur)
            marge = cote * 0.08 * (1 - netteté)
            case = QRectF(r.left() + i * cote, r.top() + j * cote, cote, cote)
            p.drawRoundedRect(case.adjusted(marge, marge, -marge, -marge), marge * 3, marge * 3)
    # reflet qui traverse le carre
    centre = (phase * 0.09) % 1.6 - 0.3
    reflet = QLinearGradient(r.topLeft(), r.bottomRight())
    for ecart, alpha in ((-0.16, 0), (0.0, 62), (0.16, 0)):
        reflet.setColorAt(min(1.0, max(0.0, centre + ecart)), QColor(255, 255, 255, alpha))
    p.fillRect(r, QBrush(reflet))
    # etincelles qui montent
    for k in range(18):
        t = (phase * (0.035 + (k % 5) * 0.006) + k * 0.137) % 1
        x = r.left() + r.width() * ((k * 0.618) % 1) + 8 * math.sin(phase * 0.5 + k)
        y = r.bottom() - r.height() * t
        eclat = QColor(255, 255, 255, int(190 * math.sin(math.pi * t)))
        p.setBrush(eclat)
        taille = 1.2 + (k % 3) * 0.6
        p.drawEllipse(QPointF(x, y), taille, taille)
    # phrase d'etat et temps ecoule sur un voile lisible
    voile = QLinearGradient(QPointF(0, r.bottom() - 74), QPointF(0, r.bottom()))
    voile.setColorAt(0.0, QColor(0, 0, 0, 0))
    voile.setColorAt(1.0, QColor(0, 0, 0, 200))
    p.fillRect(QRectF(r.left(), r.bottom() - 74, r.width(), 74), QBrush(voile))
    police = QFont(POLICE)
    police.setPixelSize(13)
    police.setWeight(QFont.DemiBold)
    p.setFont(police)
    bas = QRectF(r.left() + 18, r.bottom() - 36, r.width() - 36, 22)
    p.setPen(QColor("#ffffff"))
    p.drawText(bas, Qt.AlignLeft | Qt.AlignVCenter, langue.t(phrase_image(ecoule)))
    p.drawText(bas, Qt.AlignRight | Qt.AlignVCenter, f"{int(ecoule)} s")
    p.restore()


class _Choix(QPushButton):
    """Une ligne du sélecteur : coche ou cadenas, titre et précision."""

    def __init__(self, titre, detail, actif, verrou):
        super().__init__(titre)
        self.detail, self.actif, self.verrou = detail, actif, verrou
        self.setFixedHeight(52 if detail else 36)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_Hover)
        self.setCursor(Qt.ArrowCursor if verrou else Qt.PointingHandCursor)
        self.setAccessibleName(f"{titre} : {detail}" if detail else titre)
        self.setEnabled(not verrou)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.isEnabled() and (self.underMouse() or self.hasFocus()):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#313235" if SOMBRE else "#e9eef6"))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0, 1, 0, -1), 14, 14)
        titre = QColor("#e3e3e3" if SOMBRE else "#1f1f1f")
        doux = QColor("#9aa0a6" if SOMBRE else "#5f6368")
        p.setPen(QPen(titre, 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        x, y = 23.0, self.height() / 2
        if self.verrou:
            p.drawRoundedRect(QRectF(x - 6, y - 2, 12, 10), 2.5, 2.5)
            p.drawArc(QRectF(x - 3.8, y - 8, 7.6, 10), 0, 180 * 16)
            p.drawPoint(QPointF(x, y + 3))
        elif self.actif:
            p.drawPolyline([QPointF(x - 6, y), QPointF(x - 2, y + 4.5), QPointF(x + 6, y - 4.5)])
        police = QFont(POLICE)
        police.setPixelSize(14)
        police.setWeight(QFont.Medium)
        p.setFont(police)
        p.setPen(titre)
        if self.detail:
            p.drawText(QRectF(44, y - 19, self.width() - 52, 19), Qt.AlignVCenter, self.text())
        else:
            p.drawText(QRectF(44, y - 10, self.width() - 52, 20), Qt.AlignVCenter, self.text())
        if self.detail:
            police.setPixelSize(13)
            police.setWeight(QFont.Normal)
            p.setFont(police)
            p.setPen(doux)
            p.drawText(QRectF(44, y + 1, self.width() - 52, 18), Qt.AlignVCenter, self.detail)


class MenuChoix(QFrame):
    """Petit menu flottant au-dessus d'un sélecteur (style Gemini)."""

    ferme = Signal()

    def __init__(self, parent, lignes, choisir):
        """`lignes` : (clé, titre, détail, active, verrouillée)."""
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setAttribute(Qt.WA_NoMouseReplay)  # recliquer le sélecteur referme seulement
        self.setFixedWidth(264)
        pile = QVBoxLayout(self)
        pile.setContentsMargins(8, 8, 8, 8)
        pile.setSpacing(0)
        self.lignes = {}
        for cle, titre, detail, actif, verrou in lignes:
            b = _Choix(titre, detail, actif, verrou)
            b.clicked.connect(lambda _=False, k=cle: (self.close(), choisir(k)))
            pile.addWidget(b)
            self.lignes[cle] = b
        self.adjustSize()

    def ouvrir(self, ancre):
        coin = ancre.mapToGlobal(QPoint(ancre.width(), 0))
        ecran = QApplication.screenAt(coin) or QApplication.primaryScreen()
        zone = ecran.availableGeometry()
        x = max(zone.left(), coin.x() - self.width())
        y = coin.y() - self.height() - 8
        if y < zone.top():
            y = coin.y() + ancre.height() + 8
        self.move(x, y)
        transitions.ouvrir_en_fondu(self, 8 if y < coin.y() else -8, 140)
        self.show()
        next((b for b in self.lignes.values() if b.actif and b.isEnabled()), self).setFocus()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Up, Qt.Key_Down):
            self.focusNextPrevChild(e.key() == Qt.Key_Down)
            return
        super().keyPressEvent(e)

    def hideEvent(self, e):
        super().hideEvent(e)
        self.ferme.emit()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(contour(), 1))
        p.setBrush(QColor("#1f2022" if SOMBRE else "#ffffff"))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), RAYON_M, RAYON_M)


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

    def __init__(
        self,
        parent,
        icone,
        texte="",
        fond=GRIS,
        fond_survol=c("#e2e6ec"),
        encre=DOUX,
        encre_survol=TEXTE,
    ):
        super().__init__(parent)
        self.icone = icone
        self.couleurs = (fond, fond_survol, encre, encre_survol)
        self.survol = 0.0
        self.rayon = None  # None : pilule
        self.teinte = None  # couleur d'accent de l'icone au repos
        self.setText(texte)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.anim = QVariantAnimation(self, duration=140)
        self.anim.valueChanged.connect(self.avancer)
        self.appui = 0.0  # enfoncement, anime
        self.ouvert = False  # selecteur deplie
        self.rotation = 0.0  # chevron : 0 vers le bas, 1 vers le haut
        self.pressed.connect(lambda: self._animer_appui(1.0, 70))
        self.released.connect(lambda: self._animer_appui(0.0, 180))

    def _animer_appui(self, cible, duree):
        def appliquer(v):
            self.appui = v
            self.update()

        transitions.animer(self, appliquer, self.appui, cible, duree)

    def tourner(self, ouvert):
        self.ouvert = ouvert

        def appliquer(v):
            self.rotation = v
            self.update()

        transitions.animer(self, appliquer, self.rotation, 1.0 if ouvert else 0.0)

    def setText(self, texte):
        super().setText(texte)
        if texte:
            self.setAccessibleName(texte)  # lecteur d'ecran : le texte du bouton

    def setToolTip(self, texte):
        super().setToolTip(texte)
        if not self.text():  # bouton a icone seule : l'infobulle sert de nom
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
        if self.appui:
            d = 1.8 * self.appui
            r.adjust(d, d, -d, -d)
        p.setPen(Qt.NoPen)
        p.setBrush(melange(fond, fond_s, t))
        rayon = self.rayon or r.height() / 2
        p.drawRoundedRect(r, rayon, rayon)

        couleur = melange(encre, encre_s, t)
        c = r.center()
        if self.icone == "choix":  # selecteur : libelle puis chevron
            f = QFont(POLICE)
            f.setPixelSize(13)
            f.setWeight(QFont.DemiBold)
            p.setFont(f)
            p.setPen(couleur)
            p.drawText(r.adjusted(14, 0, -28, 0), Qt.AlignVCenter | Qt.AlignRight, self.text())
            p.setPen(QPen(couleur, TRAIT, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            x, y = r.right() - 16, c.y()
            p.translate(x, y)
            p.rotate(180 * self.rotation)
            p.drawLine(QPointF(-4, -2), QPointF(0, 2))
            p.drawLine(QPointF(0, 2), QPointF(4, -2))
            return
        if self.text():
            c = QPointF(r.left() + 20, c.y())
            f = QFont(POLICE)
            f.setPixelSize(12 if "\n" in self.text() else 13)
            f.setWeight(QFont.DemiBold)
            p.setFont(f)
            p.setPen(couleur)
            if "\n" in self.text():
                p.drawText(
                    r.adjusted(34, 2, -6, -2), Qt.AlignVCenter | Qt.TextWordWrap, self.text()
                )
            else:
                p.drawText(r.adjusted(34, 0, -8, 0), Qt.AlignVCenter, self.text())
        if self.teinte and self.isEnabled() and encre == DOUX:
            couleur = QColor(self.teinte)
        self.dessiner_icone(p, c, couleur)

    def dessiner_icone(self, p, c, couleur):
        x, y = c.x(), c.y()
        p.setPen(QPen(couleur, TRAIT, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        if self.icone == "image":  # cadre photo + montagne
            p.drawRoundedRect(QRectF(x - 8, y - 7, 16, 14), 2.5, 2.5)
            p.drawEllipse(QPointF(x - 3.5, y - 2.5), 1.2, 1.2)
            p.drawLine(QPointF(x - 6.5, y + 4), QPointF(x - 2.5, y + 0.5))
            p.drawLine(QPointF(x - 2.5, y + 0.5), QPointF(x + 1, y + 3.5))
            p.drawLine(QPointF(x + 1, y + 3.5), QPointF(x + 3.5, y + 1))
            p.drawLine(QPointF(x + 3.5, y + 1), QPointF(x + 6.5, y + 4))
        elif self.icone == "document":  # feuille + lignes
            p.drawRoundedRect(QRectF(x - 5.5, y - 8, 11, 16), 2, 2)
            p.drawLine(QPointF(x - 2.5, y - 3.5), QPointF(x + 2.5, y - 3.5))
            p.drawLine(QPointF(x - 2.5, y), QPointF(x + 2.5, y))
            p.drawLine(QPointF(x - 2.5, y + 3.5), QPointF(x + 0.5, y + 3.5))
        elif self.icone == "globe":  # cercle, equateur, meridien
            p.drawEllipse(QPointF(x, y), 8, 8)
            p.drawLine(QPointF(x - 8, y), QPointF(x + 8, y))
            p.drawEllipse(QPointF(x, y), 3.5, 8)
        elif self.icone == "envoyer":  # fleche vers le haut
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
        elif self.icone == "nouveau":  # plus
            p.drawLine(QPointF(x - 6, y), QPointF(x + 6, y))
            p.drawLine(QPointF(x, y - 6), QPointF(x, y + 6))
        elif self.icone == "resumer":
            for dy, fin in ((-5, 6), (0, 6), (5, 1)):
                p.drawLine(QPointF(x - 6, y + dy), QPointF(x + fin, y + dy))
        elif self.icone == "traduire":  # deux fleches opposees
            for dy, sens in ((-3, 1), (4, -1)):
                p.drawLine(QPointF(x - 6, y + dy), QPointF(x + 6, y + dy))
                for k in (-3, 3):
                    p.drawLine(QPointF(x + 6 * sens, y + dy), QPointF(x + 3 * sens, y + dy + k))
        elif self.icone == "refaire":  # fleche circulaire
            p.drawArc(QRectF(x - 6, y - 6, 12, 12), 60 * 16, 290 * 16)
            p.drawLine(QPointF(x + 3, y - 5), QPointF(x + 7, y - 5))
            p.drawLine(QPointF(x + 3, y - 5), QPointF(x + 3, y - 9))
        elif self.icone == "micro":  # micro : capsule, arc, pied
            p.drawRoundedRect(QRectF(x - 3.5, y - 9, 7, 12), 3.5, 3.5)
            p.drawArc(QRectF(x - 7, y - 6, 14, 14), 200 * 16, 140 * 16)
            p.drawLine(QPointF(x, y + 8), QPointF(x, y + 11))
            p.drawLine(QPointF(x - 3, y + 11), QPointF(x + 3, y + 11))
        elif self.icone == "lire":  # haut-parleur et onde
            haut = QPainterPath(QPointF(x - 7, y - 3))
            for px, py in (
                (x - 3, y - 3),
                (x + 1, y - 7),
                (x + 1, y + 7),
                (x - 3, y + 3),
                (x - 7, y + 3),
            ):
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
        self.palette_commandes = None  # branchee par la fenetre principale
        self.setPlaceholderText("Demande à Sigma")
        self.setFrameShape(QFrame.NoFrame)
        self.setTabChangesFocus(True)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(2)
        self.setStyleSheet(
            c(
                "QPlainTextEdit { background: transparent; color: %s; "
                "font-size: 16px; selection-background-color: %s; "
                "selection-color: %s; }" % (TEXTE, BLEU_PALE, TEXTE)
            )
        )

    def text(self):
        return self.toPlainText()

    def regler_discret(self, discret: bool):
        """Texte provisoire (dictee en cours) : couleur discrete ; sinon couleur normale."""
        encre = DOUX if discret else TEXTE
        self.setStyleSheet(
            c(
                "QPlainTextEdit { background: transparent; color: %s; "
                "font-size: 16px; selection-background-color: %s; "
                "selection-color: %s; }" % (encre, BLEU_PALE, encre)
            )
        )

    def setText(self, texte):
        self.setPlainText(texte)
        self.moveCursor(self.textCursor().MoveOperation.End)

    def lignes(self):
        return max(1, int(self.document().size().height()))

    def event(self, e):
        # Tab sert au focus : la palette ouverte le prend avant
        if (
            e.type() == QEvent.KeyPress
            and e.key() == Qt.Key_Tab
            and self.palette_commandes is not None
            and self.palette_commandes.touche(e)
        ):
            return True
        return super().event(e)

    def keyPressEvent(self, e):
        if self.palette_commandes is not None and self.palette_commandes.touche(e):
            return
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
            ctypes.windll.user32.RegisterHotKey(None, 1, 0x4003, ord("G"))
        )

    def nativeEventFilter(self, genre, message):
        if self.actif:
            from ctypes import wintypes

            msg = wintypes.MSG.from_address(int(message))
            if msg.message == 0x0312 and msg.wParam == 1:  # WM_HOTKEY
                self.action()
                return True, 0
        return False, 0
