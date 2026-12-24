"""Parser Markdown de Sigma : decoupage en blocs et conversion LaTeX lisible."""

from __future__ import annotations
import journal

import json
import re

from PySide6.QtCore import Qt

import racines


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
            while code and not code[0].strip():  # pas de ligne vide au debut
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
                except Exception as exc:
                    journal.exception("markdown_parser_bloc", exc)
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
        elif (
            len(seule) > 2
            and seule[0] == seule[-1] == "$"
            and "$" not in seule[1:-1]
            and re.search(r"\\(d?frac|sqrt|begin)\b", seule)
        ):
            vider()
            morceaux.append(("formule", seule[1:-1]))
            i += 1
            continue

        if "|" in ligne and i + 1 < len(lignes) and LIGNE_SEPARATEUR.match(lignes[i + 1]):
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

        image = re.match(r"^\s*!\[([^\]]*)\]\(([^)\s]+)\)\s*$", ligne)
        if image:
            vider()
            morceaux.append(("image", image.group(2), image.group(1)))
            i += 1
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


_SUPERSCRIPTS = str.maketrans("0123456789+-()nT", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁽⁾ⁿᵀ")


_SUBSCRIPTS = str.maketrans("0123456789+-()nijk", "₀₁₂₃₄₅₆₇₈₉₊₋₍₎ₙᵢⱼₖ")


_LATEX_SYMBOLES = {
    r"\Delta": "Δ",
    r"\delta": "δ",
    r"\alpha": "α",
    r"\beta": "β",
    r"\gamma": "γ",
    r"\theta": "θ",
    r"\lambda": "λ",
    r"\mu": "μ",
    r"\sigma": "σ",
    r"\pi": "π",
    r"\phi": "φ",
    r"\omega": "ω",
    r"\infty": "∞",
    r"\pm": "±",
    r"\mp": "∓",
    r"\ell": "ℓ",
    r"\leq": "≤",
    r"\le": "≤",
    r"\geq": "≥",
    r"\ge": "≥",
    r"\neq": "≠",
    r"\ne": "≠",
    r"\approx": "≈",
    r"\equiv": "≡",
    r"\times": "×",
    r"\cdot": "·",
    r"\div": "÷",
    r"\circ": "°",
    r"\bullet": "•",
    r"\propto": "∝",
    r"\sim": "∼",
    r"\simeq": "≃",
    r"\rightarrow": "→",
    r"\to": "→",
    r"\mapsto": "↦",
    r"\Rightarrow": "⇒",
    r"\Leftrightarrow": "⇔",
    r"\Longrightarrow": "⇒",
    r"\Longleftrightarrow": "⇔",
    r"\implies": "⇒",
    r"\iff": "⇔",
    r"\in": "∈",
    r"\notin": "∉",
    r"\subset": "⊂",
    r"\cup": "∪",
    r"\cap": "∩",
    r"\emptyset": "∅",
    r"\varnothing": "∅",
    r"\nabla": "∇",
    r"\int": "∫",
    r"\sum": "∑",
    r"\prod": "∏",
    r"\partial": "∂",
    r"\forall": "∀",
    r"\exists": "∃",
    r"\therefore": "∴",
    r"\because": "∵",
    r"\angle": "∠",
    r"\perp": "⊥",
    r"\parallel": "∥",
    r"\lfloor": "⌊",
    r"\rfloor": "⌋",
    r"\lceil": "⌈",
    r"\rceil": "⌉",
    r"\arcsin": "arcsin",
    r"\arccos": "arccos",
    r"\arctan": "arctan",
    r"\sinh": "sinh",
    r"\cosh": "cosh",
    r"\tanh": "tanh",
    r"\sin": "sin",
    r"\cos": "cos",
    r"\tan": "tan",
    r"\cot": "cot",
    r"\lim": "lim",
    r"\sup": "sup",
    r"\inf": "inf",
    r"\max": "max",
    r"\min": "min",
    r"\ln": "ln",
    r"\log": "log",
    r"\exp": "exp",
    r"\det": "det",
    r"\dim": "dim",
    r"\ker": "ker",
    r"\gcd": "pgcd",
    r"\bmod": "mod",
    r"\mathbb{R}": "ℝ",
    r"\mathbb{C}": "ℂ",
    r"\mathbb{N}": "ℕ",
    r"\mathbb{Z}": "ℤ",
    r"\mathbb{Q}": "ℚ",
    r"\mathcal{B}": "ℬ",
    r"\mathcal{N}": "𝒩",
    r"\dots": "…",
    r"\ldots": "…",
    r"\cdots": "…",
    r"\vdots": "⋮",
    r"\,": " ",
    r"\;": " ",
    r"\:": " ",
    r"\!": "",
    r"\quad": "  ",
    r"\qquad": "    ",
    r"\ ": " ",
    r"\left": "",
    r"\right": "",
    r"\displaystyle": "",
    r"\bigl": "",
    r"\bigr": "",
    r"\Bigl": "",
    r"\Bigr": "",
    r"\bigg": "",
    r"\Big": "",
    r"\big": "",
    r"\%": "%",
    r"\&": "&",
    r"\#": "#",
    r"\_": "_",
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
    s = _remplacer_cmd_2args(
        s, r"\frac", lambda a, b: f"{_paren_si_compose(a)}/{_paren_si_compose(b)}"
    )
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
