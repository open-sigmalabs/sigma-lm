"""Blocs de rendu Markdown de Sigma : texte, code, tableau, pastille, sources."""

from __future__ import annotations

import math


from PySide6.QtCore import QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import (
    QAbstractTextDocumentLayout,
    QColor,
    QDesktopServices,
    QFont,
    QFontMetrics,
    QPainter,
    QPainterPath,
    QPalette,
    QPen,
    QPixmap,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
    QTextOption,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QFrame,
    QLabel,
    QPushButton,
    QTextBrowser,
    QWidget,
)

from markdown_parser import formater_latex
from theme import c
from markdown_styles import (
    BORD,
    CODE_BORD,
    CODE_CORPS,
    CODE_ENTETE,
    GRIS_ENTETE,
    SEPARATEUR,
    TEXTE,
    colorer,
)


class BlocTexte(QTextBrowser):
    """Paragraphes, titres, listes : rendus par Qt."""

    genre = "texte"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.NoFrame)
        self.setOpenLinks(False)
        self.anchorClicked.connect(self.ouvrir_lien)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(2)
        pal = self.palette()
        pal.setColor(QPalette.Base, QColor(0, 0, 0, 0))
        pal.setColor(QPalette.Highlight, QColor(c("#e4ecfb")))
        pal.setColor(QPalette.HighlightedText, QColor(TEXTE))
        pal.setColor(QPalette.Link, QColor(c("#1f4fb4")))
        self.setPalette(pal)
        self.setStyleSheet(c("QTextBrowser { background: transparent; }"))

    def ouvrir_lien(self, url):
        from PySide6.QtGui import QDesktopServices

        if url.scheme() in ("http", "https"):
            QDesktopServices.openUrl(url)

    def maj(self, morceau, couleur=TEXTE):
        pal = self.palette()
        pal.setColor(QPalette.Text, QColor(couleur))
        self.setPalette(pal)
        self.document().setMarkdown(
            formater_latex(morceau[1]),
            QTextDocument.MarkdownDialectGitHub | QTextDocument.MarkdownNoHTML,
        )
        self.habiller()

    def habiller(self):
        doc = self.document()
        bloc = doc.begin()
        while bloc.isValid():
            curseur = QTextCursor(bloc)
            plus = QTextBlockFormat()
            plus.setLineHeight(122, QTextBlockFormat.ProportionalHeight.value)
            curseur.mergeBlockFormat(plus)
            morceaux, liens = [], []
            it = bloc.begin()
            while not it.atEnd():
                fr = it.fragment()
                if fr.charFormat().isAnchor():
                    liens.append((fr.position(), fr.length()))
                if fr.charFormat().fontFixedPitch():
                    morceaux.append((fr.position(), fr.length()))
                it += 1
            for debut, longueur in morceaux:
                curseur.setPosition(debut)
                curseur.setPosition(debut + longueur, QTextCursor.KeepAnchor)
                style = QTextCharFormat()
                style.setFontFamilies(["Cascadia Code", "Consolas"])
                style.setFontFixedPitch(True)
                style.setFontPointSize(10)
                style.setBackground(QColor(c("#f1f4f9")))
                curseur.mergeCharFormat(style)
            for debut, longueur in liens:  # le Markdown de Qt ignore la palette du widget
                curseur.setPosition(debut)
                curseur.setPosition(debut + longueur, QTextCursor.KeepAnchor)
                style = QTextCharFormat()
                style.setForeground(QColor(c("#1f4fb4")))
                curseur.mergeCharFormat(style)
            bloc = bloc.next()

    def hauteur(self, largeur):
        self.document().setTextWidth(max(80, largeur))
        return math.ceil(self.document().size().height()) + 6


class BlocCode(QWidget):
    """Carte de code : en-tete avec le langage et un bouton Copier."""

    genre = "code"
    ENTETE = 36

    def __init__(self, parent=None):
        super().__init__(parent)
        self.langue = ""
        self.code = ""
        self.corps = QTextBrowser(self)
        self.corps.setFrameShape(QFrame.NoFrame)
        self.corps.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.corps.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.corps.setStyleSheet(
            c("""
            QTextBrowser { background: transparent; border: none; }
            QScrollBar:horizontal { height: 6px; background: transparent; }
            QScrollBar::handle:horizontal {
                background: #c9d4e6; border-radius: 3px; min-width: 30px; }
            QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
            QScrollBar::add-page, QScrollBar::sub-page { background: none; }
        """)
        )
        option = QTextOption()
        option.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.corps.document().setDefaultTextOption(option)
        self.corps.document().setDocumentMargin(0)
        police = QFont("Cascadia Code")
        police.setStyleHint(QFont.Monospace)
        police.setPixelSize(13)
        self.corps.document().setDefaultFont(police)
        pal = self.corps.palette()
        pal.setColor(QPalette.Text, QColor(TEXTE))
        pal.setColor(QPalette.Base, QColor(0, 0, 0, 0))
        self.corps.setPalette(pal)

        self.etiquette = QLabel(self)
        self.etiquette.setStyleSheet(
            c("color: #3c4043; font-size: 12px; font-weight: 600; background: transparent;")
        )
        self.bouton = QPushButton("Copier", self)
        self.bouton.setCursor(Qt.PointingHandCursor)
        self.bouton.setFocusPolicy(Qt.NoFocus)
        self.bouton.setStyleSheet(
            c("""
            QPushButton { background: #ffffff; border: 1px solid #dde3ee;
                          border-radius: 13px; padding: 4px 12px;
                          color: #3c4043; font-size: 12px;
                          font-weight: 600; }
            QPushButton:hover { background: #f7f9fd; }
            QPushButton:pressed { background: #eef2fa; }
        """)
        )
        self.bouton.clicked.connect(self.copier)

    def maj(self, morceau, couleur=TEXTE):
        if (morceau[1], morceau[2]) == (self.langue, self.code) and self.code:
            return
        self.langue = morceau[1]
        self.code = morceau[2]
        self.etiquette.setText(self.langue.capitalize() if self.langue else "Code")
        doc = self.corps.document()
        doc.setPlainText(self.code)
        base = QTextCharFormat()
        base.setForeground(QColor(TEXTE))
        curseur = QTextCursor(doc)
        curseur.select(QTextCursor.Document)
        curseur.mergeCharFormat(base)
        colorer(doc, self.code, self.langue)
        self.bouton.setText("Copier")

    def copier(self):
        QApplication.clipboard().setText(self.code)
        self.bouton.setText("Copié")
        QTimer.singleShot(1500, self, lambda: self.bouton.setText("Copier"))

    def hauteur(self, largeur):
        doc = self.corps.document()
        doc.setTextWidth(max(80, largeur - 28))
        corps = math.ceil(doc.size().height()) + 10
        return self.ENTETE + corps + 8

    def resizeEvent(self, e):
        self.etiquette.setGeometry(18, 0, 200, self.ENTETE)
        self.bouton.setGeometry(self.width() - 94, 6, 78, 26)
        self.corps.setGeometry(
            14, self.ENTETE + 5, self.width() - 28, max(10, self.height() - self.ENTETE - 8)
        )

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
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


class BlocTableau(QWidget):
    """Tableau : carte arrondie, en-tete grise, lignes separees."""

    genre = "table"
    MARGE = 14
    CELLULE = 9

    def __init__(self, parent=None):
        super().__init__(parent)
        self.entetes = []
        self.lignes = []
        self.alignements = []
        self.hauteurs = []
        self.largeurs = []
        self.docs = []
        self.source = None

    def cellule(self, texte, gras, alignement):
        doc = QTextDocument(self)
        doc.setDocumentMargin(0)
        doc.setDefaultFont(self.police(gras))
        option = QTextOption(alignement)
        option.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        doc.setDefaultTextOption(option)
        doc.setMarkdown(
            formater_latex(texte),
            QTextDocument.MarkdownDialectGitHub | QTextDocument.MarkdownNoHTML,
        )
        return doc

    def maj(self, morceau, couleur=TEXTE):
        if morceau == self.source:
            return
        self.source = morceau
        self.entetes = morceau[1]
        self.lignes = morceau[2]
        self.alignements = morceau[3]
        for rang in self.docs:
            for doc in rang:
                doc.deleteLater()
        n = max(len(r) for r in [self.entetes] + self.lignes)
        alignes = (self.alignements + [Qt.AlignLeft] * n)[:n]
        self.docs = [
            [self.cellule(t, i == 0, a) for t, a in zip((rang + [""] * n)[:n], alignes)]
            for i, rang in enumerate([self.entetes] + self.lignes)
        ]

    def police(self, gras=False):
        f = QFont(QApplication.font())
        f.setPixelSize(14)
        f.setBold(gras)
        return f

    def mesurer(self, largeur):
        """Calcule les largeurs de colonnes et la hauteur des lignes."""
        colonnes = len(self.docs[0])
        naturelles = [
            math.ceil(max(r[c].idealWidth() for r in self.docs)) + 2 * self.CELLULE + 2
            for c in range(colonnes)
        ]

        dispo = largeur - 2 * self.MARGE
        # chaque colonne garde sa largeur naturelle ; la place qui reste va
        # aux colonnes longues, qui passent a la ligne
        mini = [min(n, 96) for n in naturelles]
        if sum(mini) >= dispo:
            total = sum(mini) or 1
            self.largeurs = [m * dispo / total for m in mini]
        else:
            # la place libre va d'abord aux colonnes longues ; le tableau
            # occupe toujours toute la largeur
            reste = dispo - sum(mini)
            surplus = [max(0.0, n - m) for n, m in zip(naturelles, mini)]
            if sum(surplus) <= reste:
                surplus = [
                    s + (reste - sum(surplus)) * n / sum(naturelles)
                    for s, n in zip(surplus, naturelles)
                ]
            total = sum(surplus) or 1
            self.largeurs = [m + reste * s / total for m, s in zip(mini, surplus)]

        self.hauteurs = []
        for rang in self.docs:
            for doc, large in zip(rang, self.largeurs):
                doc.setTextWidth(max(1, large - 2 * self.CELLULE))
            haut = math.ceil(max(d.size().height() for d in rang))
            self.hauteurs.append(haut + 2 * self.CELLULE)

    def hauteur(self, largeur):
        self.mesurer(largeur)
        return sum(self.hauteurs) + 2

    def paintEvent(self, e):
        if not self.entetes:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        chemin = QPainterPath()
        chemin.addRoundedRect(r, 22, 22)
        p.setPen(QPen(QColor(BORD), 1))
        p.setBrush(QColor(c("#ffffff")))
        p.drawPath(chemin)

        p.save()
        p.setClipPath(chemin)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(GRIS_ENTETE))
        p.drawRect(QRectF(r.left(), r.top(), r.width(), self.hauteurs[0]))
        p.restore()

        y = r.top()
        for i, rang in enumerate(self.docs):
            haut = self.hauteurs[i]
            if i:
                p.setPen(QPen(QColor(SEPARATEUR), 1))
                p.drawLine(int(r.left() + 1), int(y), int(r.right() - 1), int(y))
            x = r.left() + self.MARGE
            for doc, large in zip(rang, self.largeurs):
                p.save()
                p.translate(x + self.CELLULE, y + self.CELLULE)
                contexte = QAbstractTextDocumentLayout.PaintContext()
                contexte.palette.setColor(QPalette.Text, QColor(TEXTE))
                doc.documentLayout().draw(p, contexte)
                p.restore()
                x += large
            y += haut


class Pastille(QAbstractButton):
    """Une source : icone du site et nom de domaine, cliquable."""

    def __init__(self, parent, source):
        super().__init__(parent)
        self.source = source
        self.icone = QPixmap()
        self.icone.loadFromData(source["icone"])
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setToolTip(source["titre"] + "\n" + source["url"])
        self.police = QFont(QApplication.font())
        self.police.setPixelSize(12)
        self.nom = QFontMetrics(self.police).elidedText(source["domaine"], Qt.ElideRight, 170)
        self.resize(QFontMetrics(self.police).horizontalAdvance(self.nom) + 46, 32)
        self.clicked.connect(self.ouvrir)

    def ouvrir(self):
        url = QUrl(self.source["url"])
        if url.scheme() in ("http", "https"):
            QDesktopServices.openUrl(url)

    def enterEvent(self, e):
        self.update()

    leaveEvent = enterEvent

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(QColor(BORD), 1))
        p.setBrush(QColor(GRIS_ENTETE) if self.underMouse() else Qt.NoBrush)
        p.drawRoundedRect(r, 16, 16)
        case = QRectF(10, 7, 18, 18)
        p.setFont(self.police)
        if self.icone.isNull():  # pas d'icone : initiale dans un rond
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(c("#e4ecfb")))
            p.drawEllipse(case)
            p.setPen(QColor(TEXTE))
            p.drawText(case, Qt.AlignCenter, self.nom[:1].upper())
        else:
            rond = QPainterPath()
            rond.addRoundedRect(case, 5, 5)
            p.save()
            p.setClipPath(rond)
            p.drawPixmap(case, self.icone, QRectF(self.icone.rect()))
            p.restore()
        p.setPen(QColor(TEXTE))
        p.drawText(r.adjusted(36, 0, -6, 0), Qt.AlignVCenter, self.nom)


class BlocSources(QWidget):
    genre = "sources"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pastilles = []
        self.sources = None

    def maj(self, morceau, couleur=TEXTE):
        if morceau[1] == self.sources:
            return
        self.sources = morceau[1]
        for p in self.pastilles:
            p.hide()
            p.deleteLater()
        self.pastilles = [Pastille(self, s) for s in self.sources]
        for p in self.pastilles:
            p.show()

    def hauteur(self, largeur):
        x = y = 0
        for p in self.pastilles:  # retour a la ligne si besoin
            if x and x + p.width() > largeur:
                x, y = 0, y + 40
            p.move(x, y)
            x += p.width() + 8
        return y + 32
