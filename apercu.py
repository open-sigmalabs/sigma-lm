"""Ce qui partira chez NVIDIA, montre tel quel avant le clic."""

from __future__ import annotations

ROLES = {"system": "Consigne", "user": "Toi", "assistant": "Sigma"}


def _bloc(texte: str) -> str:
    # un bloc de code dans le message ne doit pas refermer celui de l'apercu
    return "```text\n" + texte.replace("```", "'''") + "\n```"


def rediger(envoi: list[dict], ecartes: int = 0) -> str:
    lignes = ["#### Contenu exact de l'envoi"]
    for message in envoi:
        contenu = message.get("content", "")
        if isinstance(contenu, list):
            parties = []
            for partie in contenu:
                if partie.get("type") == "text":
                    parties.append(partie.get("text", ""))
                else:
                    octets = len(partie.get("image_url", {}).get("url", "")) * 3 // 4
                    parties.append(f"[image jointe, environ {max(1, octets // 1024)} Ko]")
            contenu = "\n".join(parties)
        lignes += [
            f"**{ROLES.get(message.get('role'), message.get('role'))}**",
            _bloc(str(contenu)),
        ]
    if ecartes:
        lignes.append(
            f"*{ecartes} message(s) contenant des données personnelles ou des notes "
            "restent sur ta machine.*"
        )
    return "\n\n".join(lignes)
