"""Rendu Markdown pour Sigma.

Le texte est rendu par Qt. Les blocs de code et les tableaux sont dessines a
la main : carte arrondie, en-tete avec bouton Copier, lignes separees.
"""

import html
import json
import math
from pathlib import Path
import re

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QAbstractTextDocumentLayout, QBrush, QColor, QDesktopServices, QFont, QFontMetrics, QPixmap, QPainter, QPainterPath, QPalette,
    QPen, QPolygonF, QTextBlockFormat, QTextCharFormat, QTextCursor, QTextDocument,
    QTextOption,
)
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QTextBrowser,
    QVBoxLayout, QWidget,
)

try:
    from pygments.lexers import TextLexer, get_lexer_by_name
    from pygments.token import Token
    from pygments.util import ClassNotFound
    PYGMENTS = True
except ImportError:
    PYGMENTS = False

from formules import BlocFormule

import racines
from theme import SOMBRE, c

TEXTE = c("#1f1f1f")
DOUX = c("#747775")
BORD = c("#e3e6ea")
GRIS_ENTETE = c("#f0f2f5")
SEPARATEUR = c("#eceff3")
CODE_ENTETE = c("#e9effb")
CODE_CORPS = c("#f3f7fd")
CODE_BORD = c("#dfe6f5")

COULEURS_CODE = [
    (Token.Comment, c("#6e7781")),
    (Token.Literal.String, c("#0a3069")),
    (Token.Literal.Number, c("#0550ae")),
    (Token.Name.Function, c("#8250df")),
    (Token.Name.Class, c("#8250df")),
    (Token.Name.Decorator, c("#8250df")),
    (Token.Name.Builtin, c("#953800")),
    (Token.Name.Attribute, c("#0550ae")),
    (Token.Name.Tag, c("#116329")),
    (Token.Name.Variable, c("#953800")),
    (Token.Keyword, c("#cf222e")),
    (Token.Operator, c("#0550ae")),
    (Token.Punctuation, c("#57606a")),
    (Token.Error, c("#b3261e")),
] if PYGMENTS else []

LIGNE_SEPARATEUR = re.compile(r"^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$")


def decouper(texte):
    """Coupe le Markdown en morceaux : texte, code, tableau."""
    morceaux = []
    lignes = texte.split("\n")
    tampon = []
    i = 0

    def vider():
        if tampon:
            bloc = "\n".join(tampon).strip("\n")
            if bloc.strip():
                morceaux.append(("texte", bloc))
            tampon.clear()

    while i < len(lignes):
        ligne = lignes[i]

        if ligne.lstrip().startswith("```"):
            vider()
            langage = ligne.strip().lstrip("`").strip()
            i += 1
            code = []
            while i < len(lignes) and not lignes[i].lstrip().startswith("```"):
                code.append(lignes[i])
                i += 1
            ferme = i < len(lignes)
            i += 1
            while code and not code[0].strip():   # pas de ligne vide au debut
                code.pop(0)
            while code and not code[-1].strip():
                code.pop()
            contenu_bloc = "\n".join(code)
            if ferme and langage in ("sigma-graph", "sigma-map"):
                try:
                    data = json.loads(contenu_bloc)
                    if isinstance(data, dict):
                        morceaux.append(("graph" if langage == "sigma-graph" else "map", data))
                        continue
                except Exception:
                    pass
            morceaux.append(("code", langage, contenu_bloc))
            continue

        seule = ligne.strip()
        if seule.startswith("$$"):
            fin = i
            corps = seule[2:]
            while not corps.rstrip().endswith("$$") and fin + 1 < len(lignes) and fin - i < 30:
                fin += 1
                corps += " " + lignes[fin].strip()
            if corps.rstrip().endswith("$$") and corps.rstrip()[:-2].strip():
                vider()
                morceaux.append(("formule", corps.rstrip()[:-2].strip()))
                i = fin + 1
                continue
        elif (len(seule) > 2 and seule[0] == seule[-1] == "$" and "$" not in seule[1:-1]
                and re.search(r"\\(d?frac|sqrt|begin)\b", seule)):
            vider()
            morceaux.append(("formule", seule[1:-1]))
            i += 1
            continue

        if ("|" in ligne and i + 1 < len(lignes)
                and LIGNE_SEPARATEUR.match(lignes[i + 1])):
            vider()
            entetes = cellules(ligne)
            alignements = []
            for case in cellules(lignes[i + 1]):
                case = case.strip()
                if case.startswith(":") and case.endswith(":"):
                    alignements.append(Qt.AlignHCenter)
                elif case.endswith(":"):
                    alignements.append(Qt.AlignRight)
                else:
                    alignements.append(Qt.AlignLeft)
            i += 2
            lignes_tableau = []
            while i < len(lignes) and "|" in lignes[i] and lignes[i].strip():
                lignes_tableau.append(cellules(lignes[i]))
                i += 1
            morceaux.append(("table", entetes, lignes_tableau, alignements))
            continue

        tampon.append(ligne)
        i += 1

    vider()
    return morceaux


def cellules(ligne):
    ligne = ligne.strip()
    if ligne.startswith("|"):
        ligne = ligne[1:]
    if ligne.endswith("|"):
        ligne = ligne[:-1]
    return [c.strip() for c in ligne.split("|")]


def couleur_jeton(genre):
    for cle, teinte in COULEURS_CODE:
        if genre in cle:
            return teinte
    return None


def colorer(document, texte, langage):
    """Applique les couleurs de syntaxe sur un document de code."""
    if not PYGMENTS or not texte.strip():
        return
    try:
        lexer = get_lexer_by_name(langage) if langage else TextLexer()
    except ClassNotFound:
        lexer = TextLexer()
    except Exception:
        return
    try:
        jetons = list(lexer.get_tokens(texte))
    except Exception:
        return

    curseur = QTextCursor(document)
    pos = 0
    for genre, valeur in jetons:
        longueur = len(valeur)
        teinte = couleur_jeton(genre)
        if teinte and longueur and pos + longueur <= len(texte):
            curseur.setPosition(pos)
            curseur.setPosition(pos + longueur, QTextCursor.KeepAnchor)
            style = QTextCharFormat()
            style.setForeground(QColor(teinte))
            curseur.mergeCharFormat(style)
        pos += longueur


_SUPERSCRIPTS = str.maketrans("0123456789+-()nT", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁽⁾ⁿᵀ")
_SUBSCRIPTS = str.maketrans("0123456789+-()nijk", "₀₁₂₃₄₅₆₇₈₉₊₋₍₎ₙᵢⱼₖ")

_LATEX_SYMBOLES = {
    r"\Delta": "Δ", r"\delta": "δ", r"\alpha": "α", r"\beta": "β",
    r"\gamma": "γ", r"\theta": "θ", r"\lambda": "λ", r"\mu": "μ",
    r"\sigma": "σ", r"\pi": "π", r"\phi": "φ", r"\omega": "ω",
    r"\infty": "∞", r"\pm": "±", r"\mp": "∓", r"\ell": "ℓ",
    r"\leq": "≤", r"\le": "≤", r"\geq": "≥", r"\ge": "≥",
    r"\neq": "≠", r"\ne": "≠", r"\approx": "≈", r"\equiv": "≡",
    r"\times": "×", r"\cdot": "·", r"\div": "÷", r"\circ": "°",
    r"\bullet": "•", r"\propto": "∝", r"\sim": "∼", r"\simeq": "≃",
    r"\rightarrow": "→", r"\to": "→", r"\mapsto": "↦",
    r"\Rightarrow": "⇒", r"\Leftrightarrow": "⇔",
    r"\Longrightarrow": "⇒", r"\Longleftrightarrow": "⇔",
    r"\implies": "⇒", r"\iff": "⇔",
    r"\in": "∈", r"\notin": "∉", r"\subset": "⊂", r"\cup": "∪", r"\cap": "∩",
    r"\emptyset": "∅", r"\varnothing": "∅", r"\nabla": "∇",
    r"\int": "∫", r"\sum": "∑", r"\prod": "∏", r"\partial": "∂",
    r"\forall": "∀", r"\exists": "∃", r"\therefore": "∴", r"\because": "∵",
    r"\angle": "∠", r"\perp": "⊥", r"\parallel": "∥",
    r"\lfloor": "⌊", r"\rfloor": "⌋", r"\lceil": "⌈", r"\rceil": "⌉",
    r"\arcsin": "arcsin", r"\arccos": "arccos", r"\arctan": "arctan",
    r"\sinh": "sinh", r"\cosh": "cosh", r"\tanh": "tanh",
    r"\sin": "sin", r"\cos": "cos", r"\tan": "tan", r"\cot": "cot",
    r"\lim": "lim", r"\sup": "sup", r"\inf": "inf",
    r"\max": "max", r"\min": "min", r"\ln": "ln", r"\log": "log",
    r"\exp": "exp", r"\det": "det", r"\dim": "dim", r"\ker": "ker",
    r"\gcd": "pgcd", r"\bmod": "mod",
    r"\mathbb{R}": "ℝ", r"\mathbb{C}": "ℂ", r"\mathbb{N}": "ℕ",
    r"\mathbb{Z}": "ℤ", r"\mathbb{Q}": "ℚ",
    r"\mathcal{B}": "ℬ", r"\mathcal{N}": "𝒩",
    r"\dots": "…", r"\ldots": "…", r"\cdots": "…", r"\vdots": "⋮",
    r"\,": " ", r"\;": " ", r"\:": " ", r"\!": "",
    r"\quad": "  ", r"\qquad": "    ", r"\ ": " ",
    r"\left": "", r"\right": "", r"\displaystyle": "",
    r"\bigl": "", r"\bigr": "", r"\Bigl": "", r"\Bigr": "",
    r"\bigg": "", r"\Big": "", r"\big": "",
    r"\%": "%", r"\&": "&", r"\#": "#", r"\_": "_",
}


def _lire_groupe_accolades(s: str, pos: int) -> tuple[str, int]:
    """Lit un groupe {...} a partir de pos (ou un caractere unique)."""
    if pos >= len(s):
        return "", pos
    if s[pos] != "{":
        return s[pos], pos + 1
    prof = 0
    debut = pos + 1
    i = pos
    while i < len(s):
        if s[i] == "{":
            prof += 1
        elif s[i] == "}":
            prof -= 1
            if prof == 0:
                return s[debut:i], i + 1
        i += 1
    return s[debut:], len(s)


def _remplacer_cmd_2args(expr: str, cmd: str, fmt) -> str:
    out = []
    i = 0
    while i < len(expr):
        if expr.startswith(cmd, i) and (i + len(cmd) < len(expr)) and expr[i + len(cmd)] in "{ ":
            j = i + len(cmd)
            while j < len(expr) and expr[j] == " ":
                j += 1
            a, j = _lire_groupe_accolades(expr, j)
            while j < len(expr) and expr[j] == " ":
                j += 1
            b, j = _lire_groupe_accolades(expr, j)
            out.append(fmt(_traduire_math(a), _traduire_math(b)))
            i = j
        else:
            out.append(expr[i])
            i += 1
    return "".join(out)


def _remplacer_cmd_1arg(expr: str, cmd: str, fmt) -> str:
    out = []
    i = 0
    while i < len(expr):
        if expr.startswith(cmd, i) and (i + len(cmd) < len(expr)) and expr[i + len(cmd)] in "{ ":
            j = i + len(cmd)
            while j < len(expr) and expr[j] == " ":
                j += 1
            a, j = _lire_groupe_accolades(expr, j)
            out.append(fmt(_traduire_math(a)))
            i = j
        else:
            out.append(expr[i])
            i += 1
    return "".join(out)


def _paren_si_compose(s: str) -> str:
    s = s.strip()
    if any(op in s[1:] for op in (" + ", " - ", "+", "-")):
        return f"({s})"
    return s


def _traduire_environnement(expr: str) -> str:
    """Matrices et systemes : pmatrix, bmatrix, vmatrix, cases."""

    def _env(m):
        env, corps = m.group(1), m.group(2)
        lignes = [l.strip() for l in corps.split(r"\\") if l.strip()]
        cellules = []
        for ligne in lignes:
            cellules.append("  ".join(_traduire_math(c.strip()) for c in ligne.split("&")).strip())
        interieur = " ; ".join(cellules)
        if env == "bmatrix":
            return "[" + interieur + "]"
        if env in ("vmatrix", "Vmatrix"):
            return "|" + interieur + "|"
        if env == "cases":
            return "{ " + interieur + " }"
        return "(" + interieur + ")"

    return re.sub(
        r"\\begin\{(pmatrix|bmatrix|vmatrix|Vmatrix|matrix|cases)\}([\s\S]*?)\\end\{\1\}",
        _env,
        expr,
    )


def _traduire_math(expr: str) -> str:
    s = expr.strip()
    s = _traduire_environnement(s)
    s = s.replace(r"\dfrac", r"\frac").replace(r"\tfrac", r"\frac")
    s = re.sub(
        r"\\sqrt\s*\[\s*([^\]]*)\s*\]\s*\{([^{}]*)\}",
        lambda m: racines.racine_texte(m.group(1), racines.vers_texte(m.group(2))),
        s,
    )
    for cmd, sym in sorted(_LATEX_SYMBOLES.items(), key=lambda kv: -len(kv[0])):
        s = s.replace(cmd, sym)
    s = re.sub(r"\blim_\{([^{}]*)\}", lambda m: "lim(" + m.group(1) + ")", s)
    s = _remplacer_cmd_2args(s, r"\frac", lambda a, b: f"{_paren_si_compose(a)}/{_paren_si_compose(b)}")
    s = _remplacer_cmd_1arg(s, r"\sqrt", lambda a: racines.racine_texte("", a))
    s = _remplacer_cmd_1arg(s, r"\bar", lambda a: f"{a}̄")
    s = _remplacer_cmd_1arg(s, r"\overline", lambda a: f"{a}̄")
    s = _remplacer_cmd_1arg(s, r"\vec", lambda a: a)
    s = _remplacer_cmd_1arg(s, r"\hat", lambda a: a)
    s = _remplacer_cmd_1arg(s, r"\text", lambda a: a)
    s = _remplacer_cmd_1arg(s, r"\mathrm", lambda a: a)
    s = _remplacer_cmd_1arg(s, r"\mathcal", lambda a: a)
    s = _remplacer_cmd_1arg(s, r"\operatorname", lambda a: a)

    # Exposants ^(...) et indices _(...)
    def _sup(m):
        contenu = m.group(1) or m.group(2)
        if set(contenu) <= set("0123456789+-()nT"):
            return contenu.translate(_SUPERSCRIPTS)
        return f"^({contenu})"

    def _sub(m):
        contenu = m.group(1) or m.group(2)
        if set(contenu) <= set("0123456789+-()nijk"):
            return contenu.translate(_SUBSCRIPTS)
        return f"_{contenu}"

    s = re.sub(r"\^(?:\{([^}]+)\}|([0-9nT]))", _sup, s)
    s = re.sub(r"_(?:\{([^}]+)\}|([0-9nijk]))", _sub, s)
    s = racines.vers_texte(s)
    s = s.replace("{", "").replace("}", "")
    return " ".join(s.split())


def formater_latex(texte: str) -> str:
    """Convertit les blocs $$...$$ et $...$ en typographie mathematique lisible par Qt."""
    parties = re.split(r"(`[^`\n]*`)", texte)
    for idx, p in enumerate(parties):
        if idx % 2:
            continue
        p = re.sub(r"\$\$([\s\S]+?)\$\$", lambda m: "**" + _traduire_math(m.group(1)) + "**", p)
        p = re.sub(r"(?<!\$)\$([^$\n]+?)\$(?!\$)", lambda m: _traduire_math(m.group(1)), p)
        parties[idx] = p
    return "".join(parties)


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
        pal.setColor(QPalette.Highlight, QColor(c("#d3e3fd")))
        pal.setColor(QPalette.HighlightedText, QColor(TEXTE))
        pal.setColor(QPalette.Link, QColor(c("#0b57d0")))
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
            morceaux = []
            it = bloc.begin()
            while not it.atEnd():
                fr = it.fragment()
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
        self.corps.setStyleSheet(c("""
            QTextBrowser { background: transparent; border: none; }
            QScrollBar:horizontal { height: 6px; background: transparent; }
            QScrollBar::handle:horizontal {
                background: #c9d4e6; border-radius: 3px; min-width: 30px; }
            QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
            QScrollBar::add-page, QScrollBar::sub-page { background: none; }
        """))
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
        self.etiquette.setStyleSheet(c(
            "color: #3c4043; font-size: 12px; font-weight: 600; "
            "background: transparent;"))
        self.bouton = QPushButton("Copier", self)
        self.bouton.setCursor(Qt.PointingHandCursor)
        self.bouton.setFocusPolicy(Qt.NoFocus)
        self.bouton.setStyleSheet(c("""
            QPushButton { background: #ffffff; border: 1px solid #dde3ee;
                          border-radius: 13px; padding: 3px 14px;
                          color: #3c4043; font-size: 12px;
                          font-weight: 600; }
            QPushButton:hover { background: #f7f9fd; }
            QPushButton:pressed { background: #eef2fa; }
        """))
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
        self.corps.setGeometry(14, self.ENTETE + 5, self.width() - 28,
                               max(10, self.height() - self.ENTETE - 8))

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
            QTextDocument.MarkdownDialectGitHub | QTextDocument.MarkdownNoHTML)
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
            [self.cellule(t, i == 0, a)
             for t, a in zip((rang + [""] * n)[:n], alignes)]
            for i, rang in enumerate([self.entetes] + self.lignes)]

    def police(self, gras=False):
        f = QFont(QApplication.font())
        f.setPixelSize(14)
        f.setBold(gras)
        return f

    def mesurer(self, largeur):
        """Calcule les largeurs de colonnes et la hauteur des lignes."""
        colonnes = len(self.docs[0])
        naturelles = [
            math.ceil(max(r[c].idealWidth() for r in self.docs))
            + 2 * self.CELLULE + 2
            for c in range(colonnes)]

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
                surplus = [s + (reste - sum(surplus)) * n / sum(naturelles)
                           for s, n in zip(surplus, naturelles)]
            total = sum(surplus) or 1
            self.largeurs = [m + reste * s / total
                             for m, s in zip(mini, surplus)]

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
        self.nom = QFontMetrics(self.police).elidedText(
            source["domaine"], Qt.ElideRight, 170)
        self.resize(
            QFontMetrics(self.police).horizontalAdvance(self.nom) + 46, 32)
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
        p.setBrush(QColor(GRIS_ENTETE) if self.underMouse()
                   else Qt.NoBrush)
        p.drawRoundedRect(r, 16, 16)
        case = QRectF(10, 7, 18, 18)
        p.setFont(self.police)
        if self.icone.isNull():  # pas d'icone : initiale dans un rond
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(c("#d3e3fd")))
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


def _pas_grille(etendue: float, cible: int = 6) -> float:
    if etendue <= 0 or not math.isfinite(etendue):
        return 1.0
    brut = etendue / max(2, cible)
    exp = math.floor(math.log10(brut))
    frac = brut / (10 ** exp)
    if frac <= 1.5:
        nice = 1.0
    elif frac <= 3.5:
        nice = 2.0
    elif frac <= 7.5:
        nice = 5.0
    else:
        nice = 10.0
    return nice * (10 ** exp)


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
        p.drawText(QRectF(r.left() + 16, r.top(), r.width() - 180, entete_h), Qt.AlignVCenter, titre)

        zone = QRectF(r.left() + 42, r.top() + entete_h + 12, r.width() - 58, r.height() - entete_h - 38)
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

    def _cadre_axes(self, p: QPainter, zone: QRectF, xmin: float, xmax: float, ymin: float, ymax: float):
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
            p.drawText(QRectF(zone.left() - 40, py - 8, 36, 16), Qt.AlignRight | Qt.AlignVCenter, _fmt_axe(y0))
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
                pts = [pt for pt in courbes[idx].get("points", []) if pt[1] is not None and a <= pt[0] <= b]
                if len(pts) >= 2:
                    poly = QPolygonF()
                    y_base = ty(min(max(0.0, ymin), ymax))
                    poly.append(QPointF(tx(pts[0][0]), y_base))
                    for px_v, py_v in pts:
                        poly.append(QPointF(tx(px_v), ty(py_v)))
                    poly.append(QPointF(tx(pts[-1][0]), y_base))
                    col = QColor(aire.get("couleur", "#3186ff"))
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
            col = QColor(c_spec.get("couleur", "#3186ff"))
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
            p.setPen(QPen(QColor(FOND_CARTE := c("#ffffff")), 1.5))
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
            p.setBrush(QColor(c_spec.get("couleur", "#3186ff")))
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
        col = QColor(self.spec.get("couleur", "#3186ff"))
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
            col = QColor("#ff6d00" if b.get("actif") else "#3186ff")
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawRoundedRect(rect_b, 3, 3)
            if i % pas_etiquette == 0:
                p.setPen(QColor(DOUX))
                p.drawText(QRectF(cx - 18, zone.bottom() + 2, 36, 16), Qt.AlignCenter, b.get("label", ""))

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
            col = QColor(v.get("couleur", "#3186ff"))
            vx, vy = tx(float(v["x"])), ty(float(v["y"]))
            p.setPen(QPen(col, 2.2, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(ox, oy), QPointF(vx, vy))
            p.setBrush(col)
            p.drawEllipse(QPointF(vx, vy), 3.5, 3.5)
            p.drawText(QPointF(vx + 5, vy - 5), v.get("label", ""))


_LEAFLET_CACHE: tuple[str, str] | None = None


def _charger_leaflet_local() -> tuple[str, str]:
    """Charge leaflet.css et leaflet.js embarques dans assets/ (hors-ligne)."""
    global _LEAFLET_CACHE
    if _LEAFLET_CACHE is not None:
        return _LEAFLET_CACHE
    from chemins import DOSSIER_RESSOURCES
    dossier = DOSSIER_RESSOURCES / "assets"
    css_f, js_f = dossier / "leaflet.css", dossier / "leaflet.js"
    if css_f.exists() and js_f.exists():
        _LEAFLET_CACHE = (css_f.read_text(encoding="utf-8"), js_f.read_text(encoding="utf-8"))
    else:
        _LEAFLET_CACHE = ("", "")
    return _LEAFLET_CACHE


class BlocCarte(QWidget):
    """Carte interactive moderne (Leaflet embarque, Plan/Satellite, style BlocCode)."""

    genre = "map"
    ENTETE = 36

    def __init__(self, parent=None):
        super().__init__(parent)
        self.spec: dict = {}
        self.vue_web = None
        self.mode_satellite = False
        self.etiquette = QLabel("Carte", self)
        self.etiquette.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setToolTip("Cliquez le titre pour ouvrir dans Google Maps")
        self.etiquette.setStyleSheet(c(
            "color: #3c4043; font-size: 12px; font-weight: 600; "
            "background: transparent;"))
        self.b_couche = QPushButton("Satellite", self)
        self.b_couche.setCursor(Qt.PointingHandCursor)
        self.b_couche.setFocusPolicy(Qt.NoFocus)
        self.b_couche.setStyleSheet(c("""
            QPushButton { background: #ffffff; border: 1px solid #dde3ee;
                          border-radius: 13px; padding: 3px 12px;
                          color: #3c4043; font-size: 12px;
                          font-weight: 600; }
            QPushButton:hover { background: #f7f9fd; }
            QPushButton:pressed { background: #eef2fa; }
        """))
        self.b_couche.clicked.connect(self.basculer_couche)
        self.erreur = ""
        self.conteneur_web = QWidget(self)
        self.layout_web = QVBoxLayout(self.conteneur_web)
        self.layout_web.setContentsMargins(0, 0, 0, 0)
        self.lbl_secours = None

    def _assurer_web(self):
        if self.vue_web is not None:
            return True
        try:
            from PySide6.QtWebEngineWidgets import QWebEngineView

            self.vue_web = QWebEngineView(self.conteneur_web)
            self.vue_web.setStyleSheet("background: transparent; border: none;")
            profil = self.vue_web.page().profile()
            if "SigmaBarre" not in profil.httpUserAgent():  # exige par OpenStreetMap
                profil.setHttpUserAgent(profil.httpUserAgent() + " SigmaBarre/2.0")
            self.vue_web.titleChanged.connect(self._sur_etat)
            self.layout_web.addWidget(self.vue_web)
            return True
        except Exception:
            if self.lbl_secours is None:
                self.lbl_secours = QLabel("Carte intégrée indisponible.", self.conteneur_web)
                self.lbl_secours.setAlignment(Qt.AlignCenter)
                self.lbl_secours.setStyleSheet(c("color: #747775; font-size: 12px;"))
                self.layout_web.addWidget(self.lbl_secours)
            return False

    def ouvrir_maps(self):
        url = QUrl(self.spec.get("url", ""))
        if url.scheme() == "https" and url.host() == "www.google.com":
            QDesktopServices.openUrl(url)

    def mousePressEvent(self, e):
        # pas de bouton : on clique le titre (ou le panneau) pour ouvrir Google Maps
        if e.button() == Qt.LeftButton and (self.erreur or e.position().y() < self.ENTETE):
            self.ouvrir_maps()
        else:
            super().mousePressEvent(e)

    def _sur_etat(self, titre):
        if titre.startswith("sigma:erreur:"):
            self.signaler(titre.split(":", 2)[2])

    def signaler(self, message):
        """Remplace la page par un panneau propre, dessine sans reseau."""
        self.erreur = message
        self.setCursor(Qt.PointingHandCursor)
        self.conteneur_web.hide()
        self.b_couche.hide()
        vue = self.parent()
        while vue is not None and not isinstance(vue, Vue):
            vue = vue.parent()
        if vue is not None:
            vue.ajuster()
        self.update()

    def basculer_couche(self):
        self.mode_satellite = not self.mode_satellite
        self.b_couche.setText("Plan" if self.mode_satellite else "Satellite")
        if self.vue_web is not None:
            self.vue_web.page().runJavaScript(
                f"if (window.definirCouche) window.definirCouche({str(self.mode_satellite).lower()});"
            )

    def maj(self, morceau, couleur=TEXTE):
        if morceau[1] == self.spec:
            return
        self.spec = morceau[1]
        self.mode_satellite = False
        self.erreur = ""
        self.unsetCursor()
        self.conteneur_web.show()
        genre = "Itinéraire" if self.spec.get("type") == "itineraire" else "Carte"
        titre = self.spec.get("titre", "")
        mode = self.spec.get("mode_libelle")
        if mode and mode != "Par défaut":
            self.etiquette.setText(f"{genre} · {titre} ({mode})")
        elif titre:
            self.etiquette.setText(f"{genre} · {titre}")
        else:
            self.etiquette.setText(genre)

        embed_v1 = self.spec.get("embed_v1_url", "")
        self.b_couche.setVisible(not bool(embed_v1))
        self.b_couche.setText("Satellite")
        if embed_v1 and self._assurer_web():
            src = html.escape(embed_v1, quote=True)
            doc_html = (
                "<!doctype html><html><head><meta charset='utf-8'>"
                "<style>"
                "html,body{margin:0;padding:0;width:100%;height:100%;overflow:hidden;background:transparent;}"
                "iframe{border:0;width:100%;height:100%;border-radius:14px;display:block;}"
                "</style></head><body>"
                f"<iframe src=\"{src}\" allowfullscreen loading=\"lazy\" "
                "referrerpolicy=\"no-referrer-when-downgrade\"></iframe>"
                "</body></html>"
            )
            self.vue_web.setHtml(doc_html, QUrl("https://www.google.com/"))
        elif self._assurer_web():
            self.vue_web.setHtml(self._html_carte_moderne(), QUrl("https://sigma.local/"))
        else:
            self.signaler("La carte intégrée n'est pas disponible sur ce poste.")

    def _html_carte_moderne(self) -> str:
        """Carte interactive moderne (Leaflet embarque, Esri Plan/Satellite, marqueur anime)."""
        spec_json = json.dumps(self.spec, ensure_ascii=False).replace("<", "\\u003c")
        leaflet_css, leaflet_js = _charger_leaflet_local()
        if leaflet_css and leaflet_js:
            head_leaflet = f"<style>{leaflet_css}</style><script>{leaflet_js}</script>"
        else:
            head_leaflet = (
                '<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />'
                '<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>'
            )
        fond = "#1e1f20" if SOMBRE else "#f3f7fd"
        pilule_bg = "rgba(30,31,32,0.88)" if SOMBRE else "rgba(255,255,255,0.90)"
        pilule_fg = "#e8eaed" if SOMBRE else "#1f1f1f"
        bord = "#3c3f42" if SOMBRE else "#e3e6ea"
        filtre_nuit = "filter: invert(90%) hue-rotate(180deg) brightness(94%) contrast(92%);" if SOMBRE else ""
        return f"""<!doctype html>
<html>
<head>
<meta charset="utf-8" />
{head_leaflet}
<style>
  html, body, #map {{ margin: 0; padding: 0; width: 100%; height: 100%; background: {fond}; overflow: hidden; font-family: 'Google Sans', 'Segoe UI', sans-serif; }}
  #map {{ border-radius: 14px; }}
  .plan-sombre .leaflet-tile-pane {{ {filtre_nuit} }}
  .pin-wrap {{ background: none; border: none; }}
  .leaflet-control-attribution {{ font-size: 9px !important; opacity: 0.65; background: {pilule_bg} !important; color: {pilule_fg} !important; border-radius: 8px 0 0 0; }}
  .leaflet-bar {{ border: 1px solid {bord} !important; border-radius: 12px !important; overflow: hidden; box-shadow: 0 2px 8px rgba(0,0,0,0.08) !important; }}
  .leaflet-bar a {{ background: {pilule_bg} !important; color: {pilule_fg} !important; border-bottom: 1px solid {bord} !important; width: 28px !important; height: 28px !important; line-height: 28px !important; }}
  .badge {{
    position: absolute; bottom: 10px; left: 10px; z-index: 999;
    display: inline-flex; align-items: center; gap: 6px;
    background: {pilule_bg}; color: {pilule_fg}; border: 1px solid {bord};
    backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px);
    padding: 6px 12px; border-radius: 999px; font-size: 12px; font-weight: 600;
    box-shadow: 0 4px 14px rgba(0,0,0,0.12); pointer-events: none;
  }}
  .leaflet-tooltip.ville {{ background: {pilule_bg}; color: {pilule_fg}; border: 1px solid {bord}; border-radius: 999px; padding: 3px 10px; font-weight: 700; box-shadow: 0 3px 10px rgba(0,0,0,0.16); }}
  .leaflet-tooltip.ville::before {{ display: none; }}
  .badge-dot {{ width: 8px; height: 8px; border-radius: 50%; background: #3186ff; box-shadow: 0 0 0 3px rgba(49,134,255,0.22); }}
  .pin-wrap {{ position: relative; width: 32px; height: 38px; }}
  .pin-pulse {{
    position: absolute; left: 5px; bottom: 0px; width: 22px; height: 22px; border-radius: 50%;
    background: rgba(49,134,255,0.30); animation: sigmaPulse 2.1s ease-out infinite;
  }}
  .pin-orig .pin-pulse {{ background: rgba(19,115,51,0.30); }}
  .pin-svg {{ position: relative; z-index: 2; filter: drop-shadow(0 3px 6px rgba(15,23,42,0.35)); }}
  @keyframes sigmaPulse {{
    0% {{ transform: scale(0.55); opacity: 0.9; }}
    100% {{ transform: scale(1.9); opacity: 0; }}
  }}
</style>
</head>
<body class="plan-sombre">
<div id="map"></div>
<div id="info" class="badge"><span class="badge-dot"></span><span id="info-txt">Chargement de la carte…</span></div>
<script>
const SPEC = {spec_json};
const infoTxt = document.getElementById('info-txt');
const badge = document.getElementById('info');

function echec(message) {{ document.title = 'sigma:erreur:' + message; }}

if (typeof L === 'undefined') {{
  echec("Le moteur de carte n'a pas pu se charger.");
}} else {{
  const map = L.map('map', {{ zoomControl: true, attributionControl: true }}).setView([46.6, 2.3], 5);

  const couchePlan = L.tileLayer(
    'https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{{z}}/{{y}}/{{x}}',
    {{ maxZoom: 19, attribution: '© Esri · OpenStreetMap' }}
  );
  const coucheSat = L.tileLayer(
    'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{{z}}/{{y}}/{{x}}',
    {{ maxZoom: 19, attribution: '© Esri World Imagery' }}
  );
  const coucheLabels = L.tileLayer(
    'https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{{z}}/{{y}}/{{x}}',
    {{ maxZoom: 19 }}
  );

  couchePlan.addTo(map);
  let tuiles = 0, ratees = 0;
  couchePlan.on('tileload', () => tuiles++);
  couchePlan.on('tileerror', () => {{ if (++ratees >= 4 && !tuiles) echec("Fond de carte injoignable : vérifiez la connexion."); }});

  window.definirCouche = function(sat) {{
    if (sat) {{
      document.body.classList.remove('plan-sombre');
      if (map.hasLayer(couchePlan)) map.removeLayer(couchePlan);
      coucheSat.addTo(map);
      coucheLabels.addTo(map);
    }} else {{
      document.body.classList.add('plan-sombre');
      if (map.hasLayer(coucheSat)) map.removeLayer(coucheSat);
      if (map.hasLayer(coucheLabels)) map.removeLayer(coucheLabels);
      couchePlan.addTo(map);
    }}
  }};

  const pause = (ms) => new Promise(ok => setTimeout(ok, ms));
  const lire = async (url) => {{
    const arret = new AbortController();
    const minuteur = setTimeout(() => arret.abort(), 9000);
    try {{
      const r = await fetch(url, {{ signal: arret.signal }});
      if (!r.ok) throw new Error(r.status);
      return await r.json();
    }} finally {{ clearTimeout(minuteur); }}
  }};
  const geocoder = async (q) => {{
    const d = await lire('https://nominatim.openstreetmap.org/search?format=json&limit=1&accept-language=fr&q=' + encodeURIComponent(q));
    return d && d[0] ? {{ lat: parseFloat(d[0].lat), lon: parseFloat(d[0].lon) }} : null;
  }};

  const iconePin = (couleur) => L.divIcon({{
    className: 'pin-wrap',
    iconSize: [30, 36],
    iconAnchor: [15, 35],
    html: '<svg class="pin-svg" width="30" height="36" viewBox="0 0 32 36">' +
      '<path d="M16 1C8.82 1 3 6.82 3 14c0 9.75 13 21 13 21s13-11.25 13-21C29 6.82 23.18 1 16 1z" fill="' + couleur + '" stroke="#fff" stroke-width="2.2"/>' +
      '<circle cx="16" cy="14" r="4.8" fill="#fff"/></svg>'
  }});
  const texte = (t) => {{ const e = document.createElement('span'); e.textContent = t; return e; }};
  const repere = (p, nom, couleur) => L.marker([p.lat, p.lon], {{ icon: iconePin(couleur) }}).addTo(map)
    .bindTooltip(texte(nom), {{ permanent: true, direction: 'top', offset: [0, -34], className: 'ville' }});

  // chaque mode a son propre serveur : le serveur de demonstration OSRM ne calcule que la voiture
  const SERVEURS = {{ driving: 'routed-car', walking: 'routed-foot', bicycling: 'routed-bike' }};
  const NOMS = {{ driving: 'en voiture', walking: 'à pied', bicycling: 'à vélo' }};

  (async () => {{
    try {{
      if (SPEC.type === 'itineraire' && SPEC.origine && SPEC.destination) {{
        const a = await geocoder(SPEC.origine);
        await pause(1100);  // une requete par seconde au plus
        const b = await geocoder(SPEC.destination);
        if (!a || !b) return echec('Lieu introuvable sur OpenStreetMap.');
        repere(a, SPEC.origine, '#188038');
        repere(b, SPEC.destination, '#d93025');
        const cadrer = (forme) => map.fitBounds(forme.getBounds(), {{ paddingTopLeft: [50, 60], paddingBottomRight: [50, 45] }});
        const droite = () => cadrer(L.polyline([[a.lat, a.lon], [b.lat, b.lon]], {{ color: '#1a73e8', weight: 3, dashArray: '6 8' }}).addTo(map));
        const mode = SPEC.mode || 'driving';
        if (!SERVEURS[mode]) {{
          droite();
          infoTxt.textContent = 'Transports : horaires dans Google Maps (cliquez le titre)';
          return;
        }}
        try {{
          const rd = await lire(`https://routing.openstreetmap.de/${{SERVEURS[mode]}}/route/v1/driving/${{a.lon}},${{a.lat}};${{b.lon}},${{b.lat}}?overview=full&geometries=geojson`);
          const route = rd.routes[0];
          const points = route.geometry.coordinates.map(c => [c[1], c[0]]);
          L.polyline(points, {{ color: '#fff', weight: 9, opacity: 0.95 }}).addTo(map);
          cadrer(L.polyline(points, {{ color: '#1a73e8', weight: 5 }}).addTo(map));
          const min = Math.max(1, Math.round(route.duration / 60));
          const duree = min >= 60 ? `${{Math.floor(min / 60)}} h ${{String(min % 60).padStart(2, '0')}}` : `${{min}} min`;
          const km = (route.distance / 1000).toFixed(route.distance < 10000 ? 1 : 0).replace('.', ',');
          infoTxt.textContent = `${{duree}} · ${{km}} km ${{NOMS[mode]}}`;
        }} catch (_) {{
          droite();
          infoTxt.textContent = 'Trajet indisponible (ligne droite)';
        }}
      }} else {{
        const q = SPEC.destination || SPEC.lieu || SPEC.titre;
        const p = await geocoder(q);
        if (!p) return echec('Lieu introuvable sur OpenStreetMap.');
        map.setView([p.lat, p.lon], 13);
        repere(p, q, '#d93025');
        badge.style.display = 'none';
      }}
    }} catch (_) {{
      echec('Service de localisation injoignable.');
    }}
  }})();
}}
</script>
</body>
</html>"""

    def hauteur(self, largeur):
        return self.ENTETE + (150 if self.erreur else 290)

    def resizeEvent(self, e):
        self.etiquette.setGeometry(18, 0, max(100, self.width() - 120), self.ENTETE)
        self.b_couche.setGeometry(self.width() - 94, 6, 78, 26)
        self.conteneur_web.setGeometry(
            10, self.ENTETE + 6, max(40, self.width() - 20), max(40, self.height() - self.ENTETE - 14)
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
        if self.erreur:
            self._dessiner_panneau(p, r)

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
        p.drawText(QRectF(r.left() + 14, haut + 46, r.width() - 28, 20), Qt.AlignCenter, self.erreur)
        p.setPen(QColor(DOUX))
        p.drawText(QRectF(r.left() + 14, haut + 66, r.width() - 28, 20), Qt.AlignCenter,
                   "Cliquez ici pour l'afficher dans Google Maps.")


class Vue(QScrollArea):
    """Zone de reponse : empile les morceaux de Markdown."""

    taille_changee = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setStyleSheet(c("""
            QScrollArea { background: transparent; border: none; }
            QScrollBar:vertical { width: 8px; background: transparent;
                                  margin: 0; }
            QScrollBar::handle:vertical {
                background: #d5d9de; border-radius: 4px; min-height: 36px; }
            QScrollBar::handle:vertical:hover { background: #b9bfc6; }
            QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
            QScrollBar::add-page, QScrollBar::sub-page { background: none; }
        """))
        self.contenu = QWidget()
        self.contenu.setStyleSheet(c("background: transparent;"))
        self.colonne = QVBoxLayout(self.contenu)
        self.colonne.setContentsMargins(0, 0, 0, 0)
        self.colonne.setSpacing(10)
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
        return (sum(b.hauteur(self.largeur) for b in self.blocs)
                + self.colonne.spacing() * (len(self.blocs) - 1))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.regler_largeur(self.viewport().width())
        self.ajuster()
