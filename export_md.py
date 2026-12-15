"""Exporte la conversation en Markdown."""
from __future__ import annotations

import datetime
import re

ROLES = {"user": "Toi", "assistant": "Gemma"}


def rediger(historique: list[dict], maintenant: datetime.datetime | None = None) -> str:
    quand = (maintenant or datetime.datetime.now()).strftime("%d/%m/%Y %H:%M")
    lignes = [f"# Conversation avec Gemma", "", f"*Exportée le {quand}*", ""]
    for message in historique:
        nom = ROLES.get(message.get("role"), "")
        if not nom:
            continue
        texte = re.sub(r"(?i)^/(web|local)\s+", "", str(message.get("content", ""))).strip()
        if message["role"] == "user":
            lignes += [f"## {nom}", "", texte, ""]
        else:
            lignes += [f"### {nom}", "", texte, ""]
    return "\n".join(lignes).rstrip() + "\n"


def nom_fichier(maintenant: datetime.datetime | None = None) -> str:
    return "Conversation Gemma " + (maintenant or datetime.datetime.now()).strftime("%Y-%m-%d") + ".md"
