"""Renderer Markdown de Sigma : graphiques, images et vue complete."""

from __future__ import annotations

import math
import re
from pathlib import Path

from PySide6.QtCore import (
    QEasingCurve,
    QPointF,
    QPropertyAnimation,
    QRectF,
    Qt,
    QUrl,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QFont,
    QFontMetrics,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsOpacityEffect,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from bloc_carte import BlocCarte
from formules import BlocFormule
from markdown_parser import _LATEX_SYMBOLES
from markdown_blocs import (
    BlocCode,
    BlocSources,
    BlocTableau,
    BlocTexte,
)
from markdown_parser import decouper
from theme import c
from markdown_styles import (
    CODE_BORD,
    CODE_CORPS,
    CODE_ENTETE,
    DOUX,
    SEPARATEUR,
    TEXTE,
)
import langue


def _pas_grille(etendue: float, cible: int = 6) -> float:
    if etendue <= 0 or not math.isfinite(etendue):
        return 1.0
    brut = etendue / max(2, cible)
    exp = math.floor(math.log10(brut))
    frac = brut / (10**exp)
    if frac <= 1.5:
        nice = 1.0
    elif frac <= 3.5:
        nice = 2.0
    elif frac <= 7.5:
        nice = 5.0
    else:
        nice = 10.0
    return nice * (10**exp)


def _fmt_axe(v: float) -> str:
    if abs(v) < 1e-10:
        return "0"
    if abs(v - round(v)) < 1e-8 and abs(v) < 1e8:
        return str(int(round(v)))
    return f"{v:.3g}".replace(".", ",")


def joli(texte: str) -> str:
    """« x^2 - 5*x » devient « x² − 5x »."""
    s = str(texte).replace("**", "^")
    s = re.sub(r"\^([23])(?![0-9])", lambda m: "²" if m[1] == "2" else "³", s)
    s = re.sub(r"(?<=\d)\*(?=[a-zπ(])", "", s)
    return s.replace("*", "·").replace(" - ", " − ")


class BlocGraphique(QWidget):
    """Graphique vectoriel style NumWorks avec grille, courbes, barres, suites et curseur."""

    genre = "graph"
    HAUTEUR_CARTE = 265

    def __init__(self, parent=None):
        super().__init__(parent)
        self.spec: dict = {}
        self.setMouseTracking(True)
        self.souris: QPointF | None = None

    def maj(self, morceau, couleur=TEXTE):
        if morceau[1] != self.spec:
            self.spec = morceau[1]
            self.update()

    def hauteur(self, largeur):
        return self.HAUTEUR_CARTE

    def mouseMoveEvent(self, e):
        self.souris = e.position()
        self.update()

    def leaveEvent(self, e):
        self.souris = None
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        chemin = QPainterPath()
        chemin.addRoundedRect(r, 22, 22)
        p.setPen(QPen(QColor(CODE_BORD), 1))
        p.setBrush(QColor(CODE_CORPS))
        p.drawPath(chemin)

        # En-tete
        entete_h = 34.0
        p.save()
        p.setClipPath(chemin)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(CODE_ENTETE))
        p.drawRect(QRectF(r.left(), r.top(), r.width(), entete_h))
        p.restore()

        f_titre = QFont(QApplication.font())
        f_titre.setPixelSize(12)
        f_titre.setBold(True)
        p.setFont(f_titre)
        p.setPen(QColor(TEXTE))
        titre = joli(self.spec.get("titre", "Graphique"))
        p.drawText(
            QRectF(r.left() + 16, r.top(), r.width() - 180, entete_h), Qt.AlignVCenter, titre
        )

        zone = QRectF(
            r.left() + 42, r.top() + entete_h + 12, r.width() - 58, r.height() - entete_h - 38
        )
        if zone.width() < 40 or zone.height() < 40:
            return

        genre = self.spec.get("type", "courbes")
        if genre == "barres":
            self._dessiner_barres(p, r, zone, entete_h)
        elif genre == "suite":
            self._dessiner_suite(p, r, zone, entete_h)
        elif genre == "vecteurs":
            self._dessiner_vecteurs(p, r, zone, entete_h)
        else:
            self._dessiner_courbes(p, r, zone, entete_h)

    def _cadre_axes(
        self, p: QPainter, zone: QRectF, xmin: float, xmax: float, ymin: float, ymax: float
    ):
        if xmax <= xmin:
            xmax = xmin + 2.0
        if ymax <= ymin:
            ymax = ymin + 2.0

        def tx(x: float) -> float:
            return zone.left() + (x - xmin) / (xmax - xmin) * zone.width()

        def ty(y: float) -> float:
            return zone.bottom() - (y - ymin) / (ymax - ymin) * zone.height()

        p.save()
        p.setClipRect(zone.adjusted(-2, -2, 2, 2))
        f_lbl = QFont(QApplication.font())
        f_lbl.setPixelSize(10)
        p.setFont(f_lbl)

        # Grille
        pas_x = _pas_grille(xmax - xmin, 6)
        x0 = math.ceil(xmin / pas_x) * pas_x
        while x0 <= xmax + 1e-9:
            px = tx(x0)
            p.setPen(QPen(QColor(SEPARATEUR), 1))
            p.drawLine(QPointF(px, zone.top()), QPointF(px, zone.bottom()))
            x0 += pas_x

        pas_y = _pas_grille(ymax - ymin, 5)
        y0 = math.ceil(ymin / pas_y) * pas_y
        while y0 <= ymax + 1e-9:
            py = ty(y0)
            p.setPen(QPen(QColor(SEPARATEUR), 1))
            p.drawLine(QPointF(zone.left(), py), QPointF(zone.right(), py))
            y0 += pas_y

        # Axes principaux
        p.setPen(QPen(QColor(DOUX), 1.3))
        if ymin <= 0 <= ymax:
            py0 = ty(0.0)
            p.drawLine(QPointF(zone.left(), py0), QPointF(zone.right(), py0))
        if xmin <= 0 <= xmax:
            px0 = tx(0.0)
            p.drawLine(QPointF(px0, zone.top()), QPointF(px0, zone.bottom()))
        p.restore()

        # Etiquettes hors clip
        p.setFont(f_lbl)
        p.setPen(QColor(DOUX))
        x0 = math.ceil(xmin / pas_x) * pas_x
        while x0 <= xmax + 1e-9:
            px = tx(x0)
            p.drawText(QRectF(px - 22, zone.bottom() + 2, 44, 16), Qt.AlignCenter, _fmt_axe(x0))
            x0 += pas_x
        y0 = math.ceil(ymin / pas_y) * pas_y
        while y0 <= ymax + 1e-9:
            py = ty(y0)
            p.drawText(
                QRectF(zone.left() - 40, py - 8, 36, 16),
                Qt.AlignRight | Qt.AlignVCenter,
                _fmt_axe(y0),
            )
            y0 += pas_y

        return tx, ty

    def _dessiner_courbes(self, p: QPainter, r: QRectF, zone: QRectF, entete_h: float):
        xmin = float(self.spec.get("xmin", -6.0))
        xmax = float(self.spec.get("xmax", 6.0))
        ymin = float(self.spec.get("ymin", -5.0))
        ymax = float(self.spec.get("ymax", 5.0))
        tx, ty = self._cadre_axes(p, zone, xmin, xmax, ymin, ymax)

        p.save()
        p.setClipRect(zone)

        # Aires sous courbe
        courbes = self.spec.get("courbes", [])
        for aire in self.spec.get("aires", []):
            idx = int(aire.get("courbe", 0))
            if 0 <= idx < len(courbes):
                a, b = float(aire["a"]), float(aire["b"])
                pts = [
                    pt
                    for pt in courbes[idx].get("points", [])
                    if pt[1] is not None and a <= pt[0] <= b
                ]
                if len(pts) >= 2:
                    poly = QPolygonF()
                    y_base = ty(min(max(0.0, ymin), ymax))
                    poly.append(QPointF(tx(pts[0][0]), y_base))
                    for px_v, py_v in pts:
                        poly.append(QPointF(tx(px_v), ty(py_v)))
                    poly.append(QPointF(tx(pts[-1][0]), y_base))
                    col = QColor(aire.get("couleur", "#3a6fd8"))
                    col.setAlpha(55)
                    p.setPen(Qt.NoPen)
                    p.setBrush(col)
                    p.drawPolygon(poly)

        # Lignes horizontales (limites/asymptotes)
        for lh in self.spec.get("lignes_h", []):
            py = ty(float(lh["y"]))
            col = QColor(lh.get("couleur", "#0f9d58"))
            p.setPen(QPen(col, 1.4, Qt.DashLine))
            p.drawLine(QPointF(zone.left(), py), QPointF(zone.right(), py))

        # Courbes
        for c_spec in courbes:
            col = QColor(c_spec.get("couleur", "#3a6fd8"))
            style = Qt.DashLine if c_spec.get("pointille") else Qt.SolidLine
            p.setPen(QPen(col, 2.2, style, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            chemin = QPainterPath()
            actif = False
            for x_v, y_v in c_spec.get("points", []):
                if y_v is None or not math.isfinite(y_v):
                    actif = False
                    continue
                pt = QPointF(tx(x_v), ty(y_v))
                if not actif:
                    chemin.moveTo(pt)
                    actif = True
                else:
                    chemin.lineTo(pt)
            p.drawPath(chemin)

        # Points remarquables
        f_pt = QFont(QApplication.font())
        f_pt.setPixelSize(10)
        f_pt.setBold(True)
        p.setFont(f_pt)
        for pt_s in self.spec.get("points", []):
            px, py = tx(float(pt_s["x"])), ty(float(pt_s["y"]))
            p.setPen(QPen(QColor(c("#ffffff")), 1.5))
            p.setBrush(QColor("#e53935"))
            p.drawEllipse(QPointF(px, py), 4.2, 4.2)
            lbl = joli(pt_s.get("label", ""))
            if lbl and zone.contains(QPointF(px, py)):
                large = QFontMetrics(f_pt).horizontalAdvance(lbl)
                tx_l = px + 7 if px + 9 + large < zone.right() else px - 7 - large
                ty_l = max(zone.top() + 12, py - 8)
                fond = QRectF(tx_l - 4, ty_l - 11, large + 8, 15)
                p.setPen(Qt.NoPen)
                teinte = QColor(c("#ffffff"))
                teinte.setAlpha(220)
                p.setBrush(teinte)
                p.drawRoundedRect(fond, 7, 7)
                p.setPen(QColor(TEXTE))
                p.drawText(QPointF(tx_l, ty_l), lbl)

        p.restore()

        # Legende en haut a droite
        f_leg = QFont(QApplication.font())
        f_leg.setPixelSize(11)
        p.setFont(f_leg)
        lx = r.right() - 14
        for c_spec in reversed(courbes):
            lbl = joli(c_spec.get("label", ""))
            if not lbl:
                continue
            w = QFontMetrics(f_leg).horizontalAdvance(lbl) + 18
            lx -= w
            p.setPen(QColor(TEXTE))
            p.drawText(QRectF(lx + 12, r.top(), w - 12, entete_h), Qt.AlignVCenter, lbl)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(c_spec.get("couleur", "#3a6fd8")))
            p.drawEllipse(QPointF(lx + 5, r.top() + entete_h / 2), 4, 4)
            lx -= 8

        # Curseur interactif
        if self.souris and zone.contains(self.souris):
            mx, my = self.souris.x(), self.souris.y()
            xv = xmin + (mx - zone.left()) / zone.width() * (xmax - xmin)
            yv = ymax - (my - zone.top()) / zone.height() * (ymax - ymin)
            p.setPen(QPen(QColor(DOUX), 1, Qt.DotLine))
            p.drawLine(QPointF(mx, zone.top()), QPointF(mx, zone.bottom()))
            p.drawLine(QPointF(zone.left(), my), QPointF(zone.right(), my))
            coord = f"x={_fmt_axe(xv)}  y={_fmt_axe(yv)}"
            p.setPen(QColor(TEXTE))
            p.drawText(QRectF(zone.left() + 6, zone.top() + 2, 190, 18), Qt.AlignLeft, coord)

    def _dessiner_suite(self, p: QPainter, r: QRectF, zone: QRectF, entete_h: float):
        pts = self.spec.get("points", [])
        if not pts:
            return
        xs = [pt[0] for pt in pts]
        ys = [pt[1] for pt in pts]
        xmin, xmax = min(xs) - 0.5, max(xs) + 0.5
        ymin, ymax = min(0.0, min(ys)), max(0.0, max(ys))
        span = max(1.0, ymax - ymin)
        ymin -= span * 0.12
        ymax += span * 0.15
        tx, ty = self._cadre_axes(p, zone, xmin, xmax, ymin, ymax)
        col = QColor(self.spec.get("couleur", "#3a6fd8"))
        y0 = ty(0.0)
        p.save()
        p.setClipRect(zone)
        for nx, uy in pts:
            px, py = tx(nx), ty(uy)
            p.setPen(QPen(col, 1.5, Qt.DashLine))
            p.drawLine(QPointF(px, y0), QPointF(px, py))
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawEllipse(QPointF(px, py), 4.2, 4.2)
        p.restore()

    def _dessiner_barres(self, p: QPainter, r: QRectF, zone: QRectF, entete_h: float):
        barres = self.spec.get("barres", [])
        if not barres:
            return
        vals = [float(b["valeur"]) for b in barres]
        vmax = max(vals) if max(vals) > 0 else 1.0
        vmin = min(0.0, min(vals))
        n = len(barres)
        largeur_tot = zone.width() / max(1, n)
        bw = max(4.0, largeur_tot * 0.68)

        def ty(v: float) -> float:
            return zone.bottom() - (v - vmin) / max(1e-9, vmax - vmin) * zone.height()

        y0 = ty(0.0)
        p.setPen(QPen(QColor(DOUX), 1.2))
        p.drawLine(QPointF(zone.left(), y0), QPointF(zone.right(), y0))
        f_lbl = QFont(QApplication.font())
        f_lbl.setPixelSize(10)
        p.setFont(f_lbl)
        pas_etiquette = max(1, n // 12)
        for i, b in enumerate(barres):
            v = float(b["valeur"])
            cx = zone.left() + (i + 0.5) * largeur_tot
            yv = ty(v)
            rect_b = QRectF(cx - bw / 2, min(y0, yv), bw, max(2.0, abs(y0 - yv)))
            col = QColor("#ff6d00" if b.get("actif") else "#3a6fd8")
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawRoundedRect(rect_b, 3, 3)
            if i % pas_etiquette == 0:
                p.setPen(QColor(DOUX))
                p.drawText(
                    QRectF(cx - 18, zone.bottom() + 2, 36, 16), Qt.AlignCenter, b.get("label", "")
                )

    def _dessiner_vecteurs(self, p: QPainter, r: QRectF, zone: QRectF, entete_h: float):
        vecs = self.spec.get("vecteurs", [])
        coords = [abs(float(v["x"])) for v in vecs] + [abs(float(v["y"])) for v in vecs]
        lim = max(2.0, (max(coords) if coords else 2.0) * 1.25)
        tx, ty = self._cadre_axes(p, zone, -lim, lim, -lim, lim)
        ox, oy = tx(0.0), ty(0.0)
        f_lbl = QFont(QApplication.font())
        f_lbl.setPixelSize(11)
        f_lbl.setBold(True)
        p.setFont(f_lbl)
        for v in vecs:
            col = QColor(v.get("couleur", "#3a6fd8"))
            vx, vy = tx(float(v["x"])), ty(float(v["y"]))
            p.setPen(QPen(col, 2.2, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(ox, oy), QPointF(vx, vy))
            p.setBrush(col)
            p.drawEllipse(QPointF(vx, vy), 3.5, 3.5)
            p.drawText(QPointF(vx + 5, vy - 5), v.get("label", ""))


class _ZoneClic(QLabel):
    """Etiquette cliquable (image de la reponse)."""

    clic = Signal()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clic.emit()
        super().mouseReleaseEvent(e)


class BlocImage(QWidget):
    """Image locale affichee dans la reponse ; un clic l'ouvre dans la visionneuse."""

    genre = "image"

    def __init__(self, parent=None):
        super().__init__(parent)
        self._url = ""
        self.chemin = ""
        self._source = QPixmap()
        self.image = _ZoneClic(self)
        self.image.setAlignment(Qt.AlignCenter)
        self.image.setCursor(Qt.PointingHandCursor)
        self.image.setToolTip(langue.t("Ouvrir l'image"))
        self.image.clic.connect(self.ouvrir)
        self.texte = _ZoneClic(self)
        self.texte.setCursor(Qt.PointingHandCursor)
        self.texte.setToolTip(langue.t("Ouvrir l'image"))
        self.texte.setStyleSheet(c("color: #686b6e; font-size: 12px; background: transparent;"))
        self.texte.clic.connect(self.ouvrir)

    def maj(self, morceau, couleur=TEXTE):
        url = morceau[1] if len(morceau) > 1 else ""
        if url == self._url and not self._source.isNull():
            return
        self._url = url
        self.chemin = QUrl(url).toLocalFile() if url.startswith("file:") else url
        self._source = QPixmap(self.chemin)
        if self._source.isNull():
            self.image.setText(langue.t("Image introuvable."))
            self.texte.setText("")
        else:
            self._apparaitre()
            self.texte.setText(langue.t("Image enregistrée : ") + self.chemin)
            self.texte.setToolTip(self.chemin)
            self.image.setToolTip(self.chemin)

    def _apparaitre(self):
        """Fondu a l'arrivee de l'image ; l'effet est retire a la fin."""
        effet = QGraphicsOpacityEffect(self.image)
        effet.setOpacity(0.0)
        self.image.setGraphicsEffect(effet)
        fondu = QPropertyAnimation(effet, b"opacity", effet)
        fondu.setDuration(700)
        fondu.setStartValue(0.0)
        fondu.setEndValue(1.0)
        fondu.setEasingCurve(QEasingCurve.OutCubic)
        fondu.finished.connect(lambda: self.image.setGraphicsEffect(None))
        fondu.start()

    def ouvrir(self):
        if self.chemin and Path(self.chemin).exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.chemin))

    def hauteur(self, largeur):
        largeur = max(120, int(largeur))
        if self._source.isNull():
            self.image.setGeometry(0, 0, largeur, 22)
            self.texte.setGeometry(0, 0, largeur, 0)
            return 26
        pix = self._source.scaled(largeur, 380, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.image.setPixmap(pix)
        h = pix.height()
        self.image.setGeometry(0, 0, largeur, h)
        self.texte.setGeometry(0, h + 6, largeur, 20)
        return h + 30


class Vue(QScrollArea):
    """Zone de reponse : empile les morceaux de Markdown."""

    taille_changee = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setStyleSheet(
            c("""
            QScrollArea { background: transparent; border: none; }
            QScrollBar:vertical { width: 8px; background: transparent;
                                  margin: 0; }
            QScrollBar::handle:vertical {
                background: #d5d9de; border-radius: 4px; min-height: 36px; }
            QScrollBar::handle:vertical:hover { background: #b9bfc6; }
            QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
            QScrollBar::add-page, QScrollBar::sub-page { background: none; }
        """)
        )
        self.contenu = QWidget()
        self.contenu.setStyleSheet(c("background: transparent;"))
        self.colonne = QVBoxLayout(self.contenu)
        self.colonne.setContentsMargins(0, 0, 0, 0)
        self.colonne.setSpacing(12)
        self.colonne.addStretch(1)
        self.setWidget(self.contenu)
        self.blocs = []
        self.largeur = 500

    def regler_largeur(self, largeur):
        self.largeur = max(120, largeur)

    def rendre(self, texte, couleur=TEXTE, sources=()):
        morceaux = decouper(texte)
        if sources:
            morceaux.append(("sources", list(sources)))
        while len(self.blocs) > len(morceaux):
            bloc = self.blocs.pop()
            self.colonne.removeWidget(bloc)
            bloc.deleteLater()
        for i, morceau in enumerate(morceaux):
            if i < len(self.blocs) and self.blocs[i].genre == morceau[0]:
                self.blocs[i].maj(morceau, couleur)
            else:
                if i < len(self.blocs):
                    bloc = self.blocs.pop(i)
                    self.colonne.removeWidget(bloc)
                    bloc.deleteLater()
                if morceau[0] == "sources":
                    bloc = BlocSources()
                elif morceau[0] == "graph":
                    bloc = BlocGraphique()
                elif morceau[0] == "map":
                    bloc = BlocCarte()
                elif morceau[0] == "code":
                    bloc = BlocCode()
                elif morceau[0] == "table":
                    bloc = BlocTableau()
                elif morceau[0] == "formule":
                    bloc = BlocFormule(_LATEX_SYMBOLES, TEXTE)
                elif morceau[0] == "image":
                    bloc = BlocImage()
                else:
                    bloc = BlocTexte()
                bloc.maj(morceau, couleur)
                self.colonne.insertWidget(i, bloc)
                self.blocs.insert(i, bloc)
        self.ajuster()

    def texte_selectionne(self) -> str:
        """Retourne le texte eventuellement selectionne dans un des blocs."""
        for bloc in self.blocs:
            if isinstance(bloc, BlocTexte):
                sel = bloc.textCursor().selectedText().replace("\u2029", "\n").strip()
                if sel:
                    return sel
            elif isinstance(bloc, BlocCode):
                sel = bloc.corps.textCursor().selectedText().replace("\u2029", "\n").strip()
                if sel:
                    return sel
        return ""

    def ajuster(self):
        for bloc in self.blocs:
            bloc.setFixedHeight(bloc.hauteur(self.largeur))
        self.contenu.adjustSize()
        self.taille_changee.emit()

    def hauteur(self):
        if not self.blocs:
            return 0
        return sum(b.hauteur(self.largeur) for b in self.blocs) + self.colonne.spacing() * (
            len(self.blocs) - 1
        )

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.regler_largeur(self.viewport().width())
        self.ajuster()
