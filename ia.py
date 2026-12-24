import json
import sys
import urllib.request

import journal
import serveur_local
from config import MODEL, URL, avec_identite, systeme as systeme_config

SYSTEM = (
    "Tu reponds toujours en francais, meme si le message est en anglais. "
    "Tu ecris des phrases courtes et simples."
)


def ask(question):
    messages = [
        {"role": "system", "content": systeme_config()},
        {"role": "user", "content": question},
    ]
    messages = avec_identite(messages, serveur_local.modele_servi(0.5) or MODEL)
    body = json.dumps(
        {
            "model": MODEL,
            "messages": messages,
            "max_tokens": 500,
            "temperature": 0.3,
            "stream": False,
        }
    ).encode("utf-8")
    req = urllib.request.Request(URL, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        data = json.load(r)
    return data["choices"][0]["message"]["content"].strip()


def main():
    question = " ".join(sys.argv[1:]).strip()
    if not question:
        journal.console('Usage : ia "ta question"', module="ia", action="usage")
        sys.exit(2)
    if not serveur_local.demarrer():
        journal.console(
            "Erreur : le modele local ne repond pas (%s)." % URL,
            module="ia",
            action="modele_absent",
        )
        journal.console(
            "Relance installer.ps1 pour installer llama.cpp et le modele %s." % MODEL,
            module="ia",
            action="installation",
        )
        sys.exit(1)
    try:
        journal.console(ask(question), module="ia", action="reponse")
    except Exception as e:
        journal.console(
            "Erreur : le serveur local ne repond pas (%s)." % URL,
            module="ia",
            action="serveur_absent",
        )
        journal.console("Detail : %s" % e, module="ia", action="detail")
        sys.exit(1)


if __name__ == "__main__":
    main()
