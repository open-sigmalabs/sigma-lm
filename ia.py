import json
import sys
import urllib.request

from config import MODEL, URL

SYSTEM = (
    "Tu reponds toujours en francais, meme si le message est en anglais. "
    "Tu ecris des phrases courtes et simples."
)


def ask(question):
    body = json.dumps({
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": question},
        ],
        "max_tokens": 500,
        "temperature": 0.3,
        "stream": False,
    }).encode("utf-8")
    req = urllib.request.Request(URL, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        data = json.load(r)
    return data["choices"][0]["message"]["content"].strip()


def main():
    question = " ".join(sys.argv[1:]).strip()
    if not question:
        print('Usage : ia "ta question"')
        sys.exit(2)
    try:
        print(ask(question))
    except Exception as e:
        print("Erreur : le serveur local ne repond pas (%s)." % URL)
        print("Lance LM Studio avec le modele %s, ou : lms server start" % MODEL)
        print("Detail :", e)
        sys.exit(1)


if __name__ == "__main__":
    main()
