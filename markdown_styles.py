"""Styles et couleurs du rendu Markdown : palette et coloration syntaxique."""

from __future__ import annotations

from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor

try:
    from pygments.lexers import TextLexer, get_lexer_by_name
    from pygments.token import Token
    from pygments.util import ClassNotFound

    PYGMENTS = True
except ImportError:
    PYGMENTS = False

from theme import c


TEXTE = c("#1f1f1f")


DOUX = c("#686b6e")


BORD = c("#e3e6ea")


GRIS_ENTETE = c("#f0f2f5")


SEPARATEUR = c("#eceff3")


CODE_ENTETE = c("#e9effb")


CODE_CORPS = c("#f3f7fd")


CODE_BORD = c("#dfe6f5")


COULEURS_CODE = (
    [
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
    ]
    if PYGMENTS
    else []
)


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
