"""Composition de formules : fractions, racines, exposants, matrices, systemes.

Un sous-ensemble de LaTeX (celui que produisent les solveurs et les petits
modeles) est transforme en boites, puis dessine au QPainter. Aucune dependance.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QWidget

OPERATEURS = set("=+−<>≤≥≠≈±∓×÷→⇒⇔↦∈·")
FONCTIONS = {
    "sin",
    "cos",
    "tan",
    "ln",
    "log",
    "exp",
    "lim",
    "max",
    "min",
    "det",
    "arcsin",
    "arccos",
    "arctan",
}
ACCENTS = {
    "\\bar": "barre",
    "\\overline": "barre",
    "\\vec": "vecteur",
    "\\overrightarrow": "vecteur",
    "\\hat": "chapeau",
    "\\widehat": "chapeau",
}


# ------------------------------------------------------------------ boites
class Boite:
    l = 0.0  # largeur
    h = 0.0  # au-dessus de la ligne de base
    b = 0.0  # en dessous

    def dessiner(self, p: QPainter, x: float, y: float):
        pass


class Texte(Boite):
    def __init__(self, texte, taille, italique=False, marge=0.0):
        f = QFont(QApplication.font())
        f.setPixelSize(max(9, round(taille)))
        f.setItalic(italique)
        m = QFontMetricsF(f)
        self.texte, self.police, self.marge = texte, f, marge
        self.l = m.horizontalAdvance(texte) + 2 * marge + (1.5 if italique else 0)
        self.h, self.b = m.ascent() * 0.86, m.descent()

    def dessiner(self, p, x, y):
        p.setFont(self.police)
        p.drawText(QPointF(x + self.marge, y), self.texte)


class Ligne(Boite):
    def __init__(self, boites):
        self.boites = boites
        self.l = sum(q.l for q in boites)
        self.h = max((q.h for q in boites), default=0)
        self.b = max((q.b for q in boites), default=0)

    def dessiner(self, p, x, y):
        for q in self.boites:
            q.dessiner(p, x, y)
            x += q.l


def _trait(p, epaisseur):
    stylo = QPen(p.pen().color(), epaisseur, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    return stylo


class Fraction(Boite):
    def __init__(self, num, den, taille):
        self.num, self.den = num, den
        self.axe = taille * 0.30  # hauteur du trait au-dessus de la ligne de base
        self.e = max(1.0, taille / 14)
        self.l = max(num.l, den.l) + taille * 0.5
        self.h = self.axe + 3 + num.b + num.h
        self.b = max(0.0, 3 + den.h + den.b - self.axe)

    def dessiner(self, p, x, y):
        milieu = y - self.axe
        self.num.dessiner(p, x + (self.l - self.num.l) / 2, milieu - 3 - self.num.b)
        self.den.dessiner(p, x + (self.l - self.den.l) / 2, milieu + 3 + self.den.h)
        p.save()
        p.setPen(_trait(p, self.e))
        p.drawLine(QPointF(x + 2, milieu), QPointF(x + self.l - 2, milieu))
        p.restore()


class Accent(Boite):
    """Barre, fleche ou chapeau dessine au-dessus du contenu."""

    def __init__(self, contenu, genre, taille):
        self.contenu, self.genre, self.taille = contenu, genre, taille
        self.e = max(1.0, taille / 15)
        self.l = contenu.l
        self.sommet = min(contenu.h, taille * 0.74) if genre != "fraction" else contenu.h
        self.h = max(contenu.h, self.sommet + taille * 0.26)
        self.b = contenu.b

    def dessiner(self, p, x, y):
        self.contenu.dessiner(p, x, y)
        haut, t = y - self.sommet - self.taille * 0.08, self.taille
        g, d = x + 1, x + max(self.l - 1, t * 0.35)
        trace = QPainterPath(QPointF(g, haut))
        if self.genre == "chapeau":
            trace.lineTo((g + d) / 2, haut - t * 0.16)
            trace.lineTo(d, haut)
        else:
            trace.lineTo(d, haut)
            if self.genre == "vecteur":
                trace.moveTo(d - t * 0.16, haut - t * 0.11)
                trace.lineTo(d, haut)
                trace.lineTo(d - t * 0.16, haut + t * 0.11)
        p.save()
        p.setPen(_trait(p, self.e))
        p.setBrush(Qt.NoBrush)
        p.drawPath(trace)
        p.restore()


class Racine(Boite):
    def __init__(self, contenu, taille, indice=None):
        self.contenu, self.indice = contenu, indice
        self.crochet = taille * 0.62 + (indice.l * 0.9 if indice else 0)
        self.e = max(1.0, taille / 14)
        self.l = self.crochet + contenu.l + taille * 0.16
        self.h = contenu.h + 5
        self.b = contenu.b + 1

    def dessiner(self, p, x, y):
        haut, bas, d = y - self.h + 1.5, y + self.b - 1, x + self.crochet
        trace = QPainterPath(QPointF(d - self.crochet * 0.82, y - self.h * 0.30))
        trace.lineTo(d - self.crochet * 0.62, y - self.h * 0.40)
        trace.lineTo(d - self.crochet * 0.36, bas)
        trace.lineTo(d - 1.5, haut)
        trace.lineTo(x + self.l - 1, haut)
        p.save()
        p.setPen(_trait(p, self.e))
        p.setBrush(Qt.NoBrush)
        p.drawPath(trace)
        p.restore()
        if self.indice:
            self.indice.dessiner(p, x, y - self.h * 0.52)
        self.contenu.dessiner(p, d, y)


class Script(Boite):
    def __init__(self, base, haut, bas, taille):
        self.base, self.haut, self.bas = base, haut, bas
        self.monte = max(base.h - taille * 0.34, taille * 0.40)
        self.descend = max(base.b, taille * 0.20)
        self.l = base.l + max(haut.l if haut else 0, bas.l if bas else 0) + 1
        self.h = max(base.h, self.monte + haut.h if haut else 0)
        self.b = max(base.b, self.descend + bas.b if bas else 0)

    def dessiner(self, p, x, y):
        self.base.dessiner(p, x, y)
        if self.haut:
            self.haut.dessiner(p, x + self.base.l + 0.5, y - self.monte)
        if self.bas:
            self.bas.dessiner(p, x + self.base.l + 0.5, y + self.descend)


class Delimiteurs(Boite):
    """Parentheses, crochets, barres ou accolade etires a la hauteur du contenu."""

    def __init__(self, contenu, ouvrant, fermant, taille):
        self.contenu, self.ouvrant, self.fermant = contenu, ouvrant, fermant
        self.e = max(1.0, taille / 13)
        self.larg = taille * 0.34
        self.h = max(contenu.h, taille * 0.72) + 2
        self.b = max(contenu.b, taille * 0.18) + 2
        self.l = contenu.l + self.larg * (bool(ouvrant) + bool(fermant))

    def _dessine(self, p, signe, x, haut, bas, droite):
        w, mi = self.larg, (haut + bas) / 2
        a, z = (x + w * 0.75, x + w * 0.25) if not droite else (x + w * 0.25, x + w * 0.75)
        t = QPainterPath(QPointF(a, haut))
        if signe in "()":
            t.cubicTo(z, haut + (bas - haut) * 0.22, z, bas - (bas - haut) * 0.22, a, bas)
        elif signe in "[]":
            t.lineTo(z, haut)
            t.lineTo(z, bas)
            t.lineTo(a, bas)
        elif signe == "|":
            t = QPainterPath(QPointF(x + w / 2, haut))
            t.lineTo(x + w / 2, bas)
        else:  # accolade
            m = x + w / 2
            t.quadTo(m, haut, m, haut + (mi - haut) * 0.4)
            t.quadTo(m, mi, z, mi)
            t.quadTo(m, mi, m, mi + (bas - mi) * 0.6)
            t.quadTo(m, bas, a, bas)
        p.drawPath(t)

    def dessiner(self, p, x, y):
        haut, bas = y - self.h + 1, y + self.b - 1
        p.save()
        p.setPen(_trait(p, self.e))
        p.setBrush(Qt.NoBrush)
        if self.ouvrant:
            self._dessine(p, self.ouvrant, x, haut, bas, False)
        if self.fermant:
            self._dessine(p, self.fermant, x + self.l - self.larg, haut, bas, True)
        p.restore()
        self.contenu.dessiner(p, x + (self.larg if self.ouvrant else 0), y)


class Grille(Boite):
    def __init__(self, rangs, taille, a_gauche=False):
        self.rangs, self.a_gauche = rangs, a_gauche
        n = max(len(r) for r in rangs)
        self.cols = [max((r[i].l for r in rangs if i < len(r)), default=0) for i in range(n)]
        self.ecart = taille * 0.95
        self.inter = taille * 0.35
        self.hauts = [(max(q.h for q in r), max(q.b for q in r)) for r in rangs]
        total = sum(h + b for h, b in self.hauts) + self.inter * (len(rangs) - 1)
        self.l = sum(self.cols) + self.ecart * (n - 1) + 4
        axe = taille * 0.30
        self.h, self.b = total / 2 + axe, total / 2 - axe

    def dessiner(self, p, x, y):
        haut = y - self.h
        for rang, (h, b) in zip(self.rangs, self.hauts):
            cx = x + 2
            for q, large in zip(rang, self.cols):
                q.dessiner(p, cx if self.a_gauche else cx + (large - q.l) / 2, haut + h)
                cx += large + self.ecart
            haut += h + b + self.inter


# ---------------------------------------------------------------- analyse
class _Analyse:
    def __init__(self, source, symboles):
        self.s, self.i, self.symboles, self.profondeur = source, 0, symboles, 0

    def commande(self):
        j = self.i + 1
        while j < len(self.s) and self.s[j].isalpha():
            j += 1
        j = max(j, self.i + 2)
        nom, self.i = self.s[self.i : j], j
        return nom

    def brut(self):
        """Contenu textuel du groupe {...} suivant."""
        while self.i < len(self.s) and self.s[self.i] == " ":
            self.i += 1
        if self.i >= len(self.s) or self.s[self.i] != "{":
            return ""
        debut, niveau = self.i + 1, 0
        while self.i < len(self.s):
            niveau += {"{": 1, "}": -1}.get(self.s[self.i], 0)
            self.i += 1
            if not niveau:
                return self.s[debut : self.i - 1]
        return self.s[debut:]

    def argument(self, taille):
        while self.i < len(self.s) and self.s[self.i] == " ":
            self.i += 1
        if self.i >= len(self.s):
            return Ligne([])
        if self.s[self.i] == "{":
            self.i += 1
            return Ligne(self.suite(taille, "}"))
        return self.atome(taille) or Ligne([])

    def suite(self, taille, fin=""):
        """Boites jusqu'au caractere `fin` (consomme)."""
        boites = []
        self.profondeur += 1
        if self.profondeur > 40:
            raise ValueError("formule trop imbriquee")
        while self.i < len(self.s):
            car = self.s[self.i]
            if fin and car == fin:
                self.i += 1
                break
            if car in "^_":
                self.i += 1
                base = boites.pop() if boites else Texte("", taille)
                arg = self.argument(taille * 0.70)
                haut, bas = (arg, None) if car == "^" else (None, arg)
                if isinstance(base, Script) and (base.haut if car == "_" else base.bas):
                    haut, bas = haut or base.haut, bas or base.bas
                    base = base.base
                boites.append(Script(base, haut, bas, taille))
                continue
            precedent = boites[-1] if boites else None
            boite = self.atome(taille, precedent)
            if boite:
                boites.append(boite)
        self.profondeur -= 1
        return boites

    def operateur(self, signe, taille, precedent):
        unaire = precedent is None or (
            isinstance(precedent, Texte) and precedent.texte in OPERATEURS | {"(", ","}
        )
        marge = 0 if unaire and signe in "+−±∓" else taille * 0.24
        return Texte(signe, taille, marge=marge)

    def atome(self, taille, precedent=None):
        s, car = self.s, self.s[self.i]
        if car == "{":
            self.i += 1
            return Ligne(self.suite(taille, "}"))
        if car == "\\":
            if s.startswith("\\\\", self.i):
                self.i += 2
                return None
            nom = self.commande()
            if nom in ("\\frac", "\\dfrac", "\\tfrac"):
                petit = taille if self.profondeur < 3 else taille * 0.85
                return Fraction(self.argument(petit), self.argument(petit), taille)
            if nom == "\\sqrt":
                indice = None
                if self.i < len(s) and s[self.i] == "[":
                    fin = s.find("]", self.i)
                    if fin > 0:
                        indice = Texte(s[self.i + 1 : fin], taille * 0.6)
                        self.i = fin + 1
                return Racine(self.argument(taille), taille, indice)
            if nom in ACCENTS:
                return Accent(self.argument(taille), ACCENTS[nom], taille)
            if nom == "\\begin":
                return self.environnement(taille)
            if nom in ("\\text", "\\mathrm", "\\operatorname", "\\mathbf"):
                return Texte(self.brut(), taille)
            if nom in ("\\mathbb", "\\mathcal"):
                lettre = self.brut()
                return Texte(self.symboles.get("%s{%s}" % (nom, lettre), lettre), taille)
            if nom in ("\\left", "\\right", "\\displaystyle", "\\limits", "\\big", "\\Big"):
                return None
            signe = self.symboles.get(nom, nom[1:])
            if signe in FONCTIONS:
                return Texte(signe, taille, marge=taille * 0.08)
            if signe in OPERATEURS:
                return self.operateur(signe, taille, precedent)
            return Texte(signe, taille) if signe else None
        self.i += 1
        if car == "(":
            return Delimiteurs(Ligne(self.suite(taille, ")")), "(", ")", taille)
        if car == " ":
            return None
        if car.isalpha():
            return Texte(car, taille, italique=car.isascii())
        if car.isdigit():
            j = self.i
            while j < len(s) and (s[j].isdigit() or (s[j] == "," and s[j + 1 : j + 2].isdigit())):
                j += 1
            nombre, self.i = s[self.i - 1 : j], j
            return Texte(nombre, taille)
        signe = "−" if car == "-" else car
        if signe in OPERATEURS:
            return self.operateur(signe, taille, precedent)
        return Texte(signe, taille, marge=1 if car in ",;" else 0)

    def environnement(self, taille):
        nom = self.brut()
        fin = "\\end{%s}" % nom
        j = self.s.find(fin, self.i)
        corps = self.s[self.i : j if j >= 0 else len(self.s)]
        self.i = j + len(fin) if j >= 0 else len(self.s)
        rangs = []
        for ligne in corps.split("\\\\"):
            if ligne.strip():
                rangs.append(
                    [
                        Ligne(_Analyse(c.strip(), self.symboles).suite(taille))
                        for c in ligne.split("&")
                    ]
                )
        if not rangs:
            return Ligne([])
        ouvrant, fermant = {"bmatrix": "[]", "vmatrix": "||", "pmatrix": "()"}.get(nom, ("", ""))[
            :2
        ] or ("", "")
        if nom == "cases":
            ouvrant = "{"
        return Delimiteurs(Grille(rangs, taille, nom == "cases"), ouvrant, fermant, taille)


def composer(latex: str, taille: float, symboles: dict[str, str]) -> list[Boite]:
    """Boites de premier niveau (pour pouvoir couper a la ligne sur les « = »)."""
    return _Analyse(latex.strip(), symboles).suite(taille)


def couper(boites: list[Boite], largeur: float) -> list[Ligne]:
    """Coupe une longue egalite avant un « = » plutot que de la retrecir."""
    morceaux, courant = [], []
    for q in boites:
        if isinstance(q, Texte) and q.texte in ("=", "≈", "⇒", "⇔") and courant:
            morceaux.append(courant)
            courant = []
        courant.append(q)
    morceaux.append(courant)
    lignes, ligne = [], []
    for morceau in morceaux:
        if ligne and Ligne(ligne + morceau).l > largeur:
            lignes.append(Ligne(ligne))
            ligne = []
        ligne += morceau
    lignes.append(Ligne(ligne))
    return lignes


class BlocFormule(QWidget):
    """Formule centree ; double-clic pour copier le LaTeX."""

    genre = "formule"
    TAILLE = 17
    MARGE = 7

    def __init__(self, symboles, couleur, parent=None):
        super().__init__(parent)
        self.symboles = symboles
        self.couleur = couleur
        self.source = ""
        self.boites: list[Boite] = []
        self.lignes: list[Ligne] = []
        self.setToolTip("Double-clic : copier la formule (LaTeX)")

    def maj(self, morceau, couleur=None):
        if couleur:
            self.couleur = couleur
        if morceau[1] != self.source:
            self.source = morceau[1]
            try:
                self.boites = composer(self.source, self.TAILLE, self.symboles)
            except (ValueError, RecursionError):
                self.boites = [Texte(self.source[:200], 14)]
        self.update()

    def _echelle(self, ligne, largeur):
        return min(1.0, (largeur - 2 * self.MARGE) / ligne.l) if ligne.l else 1.0

    def hauteur(self, largeur):
        self.lignes = couper(self.boites, largeur - 2 * self.MARGE)
        return round(
            sum((q.h + q.b) * self._echelle(q, largeur) + self.MARGE for q in self.lignes)
            + self.MARGE
        )

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        y = float(self.MARGE)
        for ligne in self.lignes:
            k = self._echelle(ligne, self.width())
            p.save()
            p.translate(max(self.MARGE, (self.width() - ligne.l * k) / 2), y + ligne.h * k)
            p.scale(k, k)
            p.setPen(QColor(self.couleur))
            ligne.dessiner(p, 0, 0)
            p.restore()
            y += (ligne.h + ligne.b) * k + self.MARGE

    def mouseDoubleClickEvent(self, e):
        QApplication.clipboard().setText(self.source)
