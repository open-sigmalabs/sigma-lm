"""Mise a plat du Markdown pour le presse-papiers."""
import re

from markdown_vue import (
    decouper,
    formater_latex,
)


def texte_a_copier(markdown):
    """Retire la mise en forme du texte, sans jamais toucher au code."""
    morceaux = decouper(markdown)
    sortie = []
    for m in morceaux:
        if m[0] == "code":
            # un bloc seul se colle directement, sans les ```
            sortie.append(m[2] if len(morceaux) == 1
                          else "```%s\n%s\n```" % (m[1], m[2]))
        elif m[0] == "table":  # colle en colonnes dans un tableur
            sortie.append("\n".join(
                "\t".join(sans_style(c) for c in r) for r in [m[1]] + m[2]))
        elif m[0] == "map":
            url = m[1].get("url", "")
            if url:
                sortie.append(url)
        elif m[0] == "formule":
            sortie.append(sans_style(formater_latex("$$%s$$" % m[1])))
        elif m[0] == "graph":
            titre = m[1].get("titre", "")
            if titre:
                sortie.append(f"[Graphique : {titre}]")
        elif m[0] == "image":
            sortie.append(m[2] if len(m) > 2 and m[2] else m[1])
        else:
            sortie.append(sans_style(m[1]))
    return "\n\n".join(sortie).strip()


def sans_style(texte):
    parties = re.split(r"(`[^`\n]*`)", texte)  # les impairs sont du code
    for i, p in enumerate(parties):
        if i % 2:
            parties[i] = p[1:-1]
        else:
            p = re.sub(r"\*\*(.+?)\*\*", r"\1", p)
            p = re.sub(r"(?m)^(\s*)[*-] ", "\\1• ", p)
            parties[i] = re.sub(r"(?m)^#{1,6} ", "", p)
    return "".join(parties)
