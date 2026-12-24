"""Moteur d'execution Colab : demarrage, modele, execution, flux et reponses."""

from __future__ import annotations
import journal as journal_systeme

import base64
import json
import time
import uuid

import colab_mcp
import colab_oauth as oauth


def _script_upload(jeton: str, cle_modele: str, projet: str = "") -> str:
    """Script Python execute dans Colab : envoi resumable du GGUF vers appDataFolder."""
    modele = oauth.MODELES[cle_modele]
    jeton_b64 = base64.b64encode(jeton.encode()).decode()
    return f'''import base64, json, os, time, urllib.request
TOKEN = base64.b64decode("{jeton_b64}").decode()
NOM = "{modele["fichier"]}"
SRC = "/content/sigma/{modele["fichier"]}"
taille = os.path.getsize(SRC)
req = urllib.request.Request(
    "https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable",
    data=json.dumps({{"name": NOM}}).encode(),
    headers={{"Authorization": "Bearer " + TOKEN,
             "x-goog-user-project": "{projet}",
             "Content-Type": "application/json; charset=UTF-8",
             "X-Upload-Content-Type": "application/octet-stream",
             "X-Upload-Content-Length": str(taille)}}, method="POST")
loc = urllib.request.urlopen(req, timeout=60).headers["Location"]
pos = 0
bloc = 50 * 1024 * 1024
with open(SRC, "rb") as f:
    while pos < taille:
        f.seek(pos)
        donnees = f.read(min(bloc, taille - pos))
        for essai in range(4):
            try:
                req = urllib.request.Request(loc, data=donnees, method="PUT", headers={{
                    "Authorization": "Bearer " + TOKEN,
                    "Content-Range": f"bytes {{pos}}-{{pos + len(donnees) - 1}}/{{taille}}",
                    "Content-Length": str(len(donnees))}})
                urllib.request.urlopen(req, timeout=300).read()
                break
            except Exception:
                if essai == 3:
                    raise
                time.sleep(3 * (essai + 1))
        pos += len(donnees)
print("UPLOADED")
'''


def _script_demarrage(
    cle_modele: str,
    jeton: str = "",
    drive_id: str = "",
    sauvegarder: bool = False,
    projet: str = "",
) -> str:
    modele = oauth.MODELES[cle_modele]
    fichier = modele["fichier"]
    depuis_hf = (
        f'echo "Telechargement du modele ({fichier})..." >> "$D/setup.log"\n'
        f'curl -fsSL --retry 5 -C - -o "$M.part" "{modele["url"]}" >> "$D/setup.log" 2>&1\n'
        'mv "$M.part" "$M"\n'
    )
    if drive_id and jeton:
        entete_projet = f'-H "x-goog-user-project: {projet}" ' if projet else ""
        obtenir = (
            'echo "Telechargement du modele depuis Google Drive..." >> "$D/setup.log"\n'
            f'if curl -fsSL --retry 3 -H "Authorization: Bearer {jeton}" {entete_projet}-o "$M.part" '
            f'"https://www.googleapis.com/drive/v3/files/{drive_id}?alt=media" >> "$D/setup.log" 2>&1; then\n'
            'mv "$M.part" "$M"\n'
            "else\n"
            'echo "Drive indisponible, telechargement depuis Hugging Face" >> "$D/setup.log"\n'
            'rm -f "$M.part"\n' + depuis_hf + "fi\n"
        )
    else:
        obtenir = depuis_hf
    # La sauvegarde Drive passe apres READY : on peut discuter sans l'attendre.
    sauvegarde = ""
    if sauvegarder and jeton and not drive_id:
        script = base64.b64encode(_script_upload(jeton, cle_modele, projet).encode()).decode()
        sauvegarde = (
            'echo "Sauvegarde du modele sur Google Drive..." >> "$D/setup.log"\n'
            f'echo {script} | base64 -d > "$D/drive_upload.py"\n'
            'python3 "$D/drive_upload.py" >> "$D/setup.log" 2>&1 '
            '|| echo "ATTENTION: sauvegarde Drive impossible" >> "$D/setup.log"\n'
            'rm -f "$D/drive_upload.py"\n'
        )
    return f"""#!/bin/bash
set -euo pipefail
D=/content/sigma
mkdir -p "$D"
cd "$D"
M="$D/{fichier}"
trap 'echo "ERROR: echec du demarrage (ligne $LINENO)" > "$D/status"' ERR
rm -f "$D/start.sh"
echo "Installation de llama.cpp..." > "$D/setup.log"
pkill -x llama-server 2>/dev/null || true
command -v nvidia-smi >/dev/null || {{ echo "ERROR: pas de GPU dans cette session" > "$D/status"; exit 1; }}
curl -fsSL --retry 3 -o llama.tar.gz "{oauth.URL_LLAMA}" >> "$D/setup.log" 2>&1
curl -fsSL --retry 3 -o cudart.tar.gz "{oauth.URL_CUDART}" >> "$D/setup.log" 2>&1
tar -xzf llama.tar.gz
tar -xzf cudart.tar.gz
LLAMA="$(find "$D" -type f -name llama-server | head -1)"
[ -n "$LLAMA" ]
chmod +x "$LLAMA"
LIB="$(dirname "$(find "$D" -name 'libcudart.so*' | head -1)")"
export LD_LIBRARY_PATH="$LIB:$(dirname "$LLAMA"):${{LD_LIBRARY_PATH:-}}"
"$LLAMA" --version >> "$D/setup.log" 2>&1
if [ ! -f "$M" ]; then
{obtenir}fi
echo "Demarrage du serveur..." >> "$D/setup.log"
for CTX in {modele["contexte"]} 4096 2048; do
  nohup "$LLAMA" -m "$M" --host 127.0.0.1 --port {oauth.PORT_LLAMA} -c "$CTX" -ngl 99 \\
      --reasoning off --alias {oauth.MODELE_SERVI} > "$D/llama.log" 2>&1 &
  PID=$!
  for i in $(seq 1 600); do
    if curl -sf http://127.0.0.1:{oauth.PORT_LLAMA}/health >/dev/null; then
      echo "$CTX" > "$D/contexte"
      echo READY > "$D/status"
{sauvegarde}      exit 0
    fi
    kill -0 "$PID" 2>/dev/null || break
    sleep 2
  done
  kill "$PID" 2>/dev/null || true
  echo "Echec avec un contexte de $CTX" >> "$D/setup.log"
done
echo "ERROR: llama-server n'a pas demarre" > "$D/status"
echo "--- llama.log ---" >> "$D/setup.log"
tail -n 30 "$D/llama.log" >> "$D/setup.log" 2>/dev/null || true
exit 1
"""


def executer(code: str, timeout: float = 200) -> dict:
    """Execute du Python dans la session Colab et rend stdout/result."""
    donnees = oauth._lire()
    session = str(donnees.get("session", "") or "")
    if not session:
        raise oauth.ColabErreur("Aucune session Colab active : démarre-la dans Réglages → Colab.")
    resultat = colab_mcp.appel_outil(
        "execute_code",
        {
            "session": session,
            "code": code,
            "executionId": str(uuid.uuid4()),
        },
        timeout=timeout,
    )
    if isinstance(resultat, dict):
        erreur = resultat.get("executionError")
        if isinstance(erreur, dict) and (erreur.get("name") or erreur.get("value")):
            raise oauth.ColabErreur(
                f"Erreur dans la session Colab : {erreur.get('name', '')} "
                f"{erreur.get('value', '')}".strip()
            )
        return resultat
    return {"stdout": str(resultat), "result": ""}


def _code_etat(fichier: str) -> str:
    """Code Colab : statut du script puis octets deja telecharges."""
    return (
        "import pathlib\n"
        "d = pathlib.Path('/content/sigma')\n"
        "p = d / 'status'\n"
        "print(p.read_text().strip() if p.exists() else 'EN_COURS')\n"
        f"for n in ({fichier!r}, {fichier + '.part'!r}):\n"
        "    f = d / n\n"
        "    if f.exists():\n"
        "        print('OCTETS:%d' % f.stat().st_size)\n"
        "        break\n"
    )


def texte_telechargement(sortie: str, go: float) -> str:
    """Message de progression a partir de la sortie de _code_etat (vide si inconnu)."""
    for ligne in sortie.splitlines():
        if ligne.startswith("OCTETS:"):
            try:
                recu = int(ligne[7:]) / 1e9
            except ValueError:
                return ""
            part = min(100, int(recu * 100 / go))
            if part >= 99:
                return "Chargement du modèle sur le GPU…"
            taille = f"{recu:.1f} / {go:.1f}".replace(".", ",")
            return f"Téléchargement du modèle : {taille} Go ({part} %)"
    return ""


def _ouvrir_session() -> str:
    """Ferme l'ancien noyau puis en ouvre un neuf (un identifiant fixe echoue au 2e essai)."""
    ancienne = str(oauth._lire().get("session", "") or "")
    if ancienne:
        try:
            colab_mcp.appel_outil("delete_session", {"name": ancienne}, timeout=30)
        except oauth.ColabErreur as exc:
            journal_systeme.exception("colab_moteur_session", exc)
    identifiant = f"{oauth.SESSION_ID}-{uuid.uuid4().hex[:8]}"
    session = colab_mcp.appel_outil(
        "create_session", {"parent": oauth.NOM_RUNTIME, "sessionId": identifiant}
    )
    nom = session.get("name") if isinstance(session, dict) else ""
    return nom or f"{oauth.NOM_RUNTIME}/sessions/{identifiant}"


def _serveur_repond() -> bool:
    test = executer(
        "import urllib.request\n"
        "try:\n"
        f"    print(urllib.request.urlopen('http://127.0.0.1:{oauth.PORT_LLAMA}/v1/models', timeout=10).read().decode()[:400])\n"
        "except Exception:\n"
        "    print('ABSENT')\n",
        timeout=60,
    )
    return oauth.MODELE_SERVI in str(test.get("stdout", ""))


def demarrer(progression=None, session_attendue=None) -> None:
    """Cree le runtime T4 si besoin, installe le modele et demarre llama-server."""
    if not oauth._verrou_demarrage.acquire(blocking=False):
        raise oauth.ColabErreur("Un démarrage Colab est déjà en cours.")
    try:
        _demarrer(progression, session_attendue)
    finally:
        oauth._verrou_demarrage.release()


def _verifier_projet(dire, verifier_annulation) -> None:
    """Premier appel Colab. Attend les droits d'un projet neuf, sinon en change."""
    for remplacement in (False, True):
        for essai in range(6):
            verifier_annulation()
            try:
                colab_mcp.appel_outil("get_subscription")
                return
            except oauth.ProjetRefuse:
                if essai == 5:
                    break
                dire("Google active les droits du projet, patiente un instant…")
                time.sleep(15)
        ancien = oauth.projet_id()
        if remplacement or not oauth.scopes_etendus():
            raise oauth.ProjetRefuse(
                f"Projet {ancien} refusé pour ce compte Google. Vérifie que tu es connecté "
                "avec le bon compte, ou colle un autre ID dans les réglages avancés."
            )
        # Projet cree avec un autre compte : on l'oublie et on en prend un a ce compte.
        dire(f"Le projet {ancien} n'appartient pas à ce compte : préparation d'un autre…")
        oauth.definir_projet("")
        oauth._modifier(modele_lance=None, session=None)
        oauth.configurer_automatiquement(progression=dire)
        if oauth.projet_id() == ancien:
            oauth.definir_projet("")
            oauth.definir_projet(oauth.creer_projet_colab(dire))
            oauth.activer_api_colab(oauth.projet_id(), dire)


def _demarrer(progression, session_attendue) -> None:
    def dire(texte):
        if progression is not None:
            try:
                progression(texte)
            except Exception as exc:
                journal_systeme.exception("colab_moteur_progression", exc)

    def verifier_annulation():
        if session_attendue and session_attendue() is False:
            raise oauth.ColabErreur("Démarrage annulé.")

    if not oauth.connecte():
        raise oauth.ColabErreur("Connecte d'abord ton compte Google.")
    if not oauth.projet_id():
        raise oauth.ColabErreur("Aucun projet Google Cloud : ouvre les réglages avancés.")
    cle = oauth.modele_choisi()
    modele = oauth.MODELES[cle]
    dire("Vérification de l'abonnement Colab…")
    _verifier_projet(dire, verifier_annulation)
    verifier_annulation()
    dire("Vérification du runtime T4…")
    if colab_mcp.etat_runtime() is None:
        dire("Recherche d'un T4 gratuit…")
        spec = colab_mcp.choisir_spec(colab_mcp.lister_specs())
        verifier_annulation()
        dire("Création de la session Colab gratuite (1 à 3 min)…")
        try:
            cree = colab_mcp.appel_outil(
                "create_runtime",
                {
                    "runtime": {"runtimeSpec": spec},
                    "runtimeId": oauth.RUNTIME_ID,
                    "requestId": str(uuid.uuid4()),
                },
                timeout=580,
            )
        except oauth.ColabErreur as exc:
            texte = str(exc).lower()
            if "precondition" in texte or "capacity" in texte or "unavailable" in texte:
                raise oauth.ColabErreur(
                    "Aucun GPU T4 gratuit libre chez Google en ce moment. "
                    "Réessaie dans quelques minutes."
                ) from None
            raise
        if not isinstance(cree, dict):
            raise oauth.ColabErreur("Création du runtime Colab impossible.")
    verifier_annulation()
    dire("Ouverture du noyau Python Colab…")
    nom = _ouvrir_session()
    oauth._modifier(session=nom, pret=False)
    if oauth._lire().get("modele_lance") == cle and _serveur_repond():
        oauth._modifier(pret=True, modele=cle, quand=time.time())
        dire("Session Colab prête : Gemma 4 26B A4B répond.")
        return

    # Le cache Drive est un bonus : aucune de ses erreurs ne bloque le demarrage.
    cache = oauth.cache_drive_actif() and oauth.scopes_etendus()
    drive_id, jeton_drive = "", ""
    if cache:
        try:
            oauth.activer_api_colab(oauth.projet_id(), dire, service="drive.googleapis.com")
            dire("Recherche du modèle sur Google Drive…")
            drive_id = oauth.drive_trouver_modele(cle)
            jeton_drive = oauth.jeton_acces()
        except oauth.ColabErreur as exc:
            dire(f"Google Drive indisponible, on continue sans ({exc})")
            cache, drive_id, jeton_drive = False, "", ""
    script = _script_demarrage(cle, jeton_drive, drive_id, cache, oauth.projet_id())
    code = (
        "import base64, pathlib, subprocess\n"
        "d = pathlib.Path('/content/sigma')\n"
        "d.mkdir(parents=True, exist_ok=True)\n"
        "subprocess.run(['pkill', '-f', '/content/sigma/start.sh'])\n"
        "subprocess.run(['pkill', '-x', 'llama-server'])\n"
        f"(d / 'start.sh').write_bytes(base64.b64decode({base64.b64encode(script.encode()).decode()!r}))\n"
        "for nom in ('status', 'llama.log'):\n"
        "    p = d / nom\n"
        "    if p.exists(): p.unlink()\n"
        "subprocess.Popen(['bash', str(d / 'start.sh')], stdout=open(d / 'setup.log', 'ab'), "
        "stderr=subprocess.STDOUT, start_new_session=True)\n"
        "print('STARTED')\n"
    )
    executer(code, timeout=90)
    dire("Installation de llama.cpp sur la machine Colab…")
    debut = time.monotonic()
    while time.monotonic() - debut < 2400:
        verifier_annulation()
        try:
            sortie = executer(_code_etat(modele["fichier"]), timeout=90)
        except oauth.ColabErreur as exc:
            if "limite" in str(exc).lower() or "429" in str(exc):
                dire("Google limite les requêtes Colab : nouvelle tentative dans 30 s…")
                time.sleep(30)
                continue
            raise
        etat = str(sortie.get("stdout", "") or "").strip()
        if etat.startswith("READY"):
            break
        if etat.startswith("ERROR"):
            journal = executer(
                "import pathlib\n"
                "d = pathlib.Path('/content/sigma')\n"
                "for nom in ('setup.log', 'llama.log'):\n"
                "    p = d / nom\n"
                "    print('--- ' + nom + ' ---')\n"
                "    print(p.read_text(errors='replace')[-1500:] if p.exists() else '(absent)')\n",
                timeout=60,
            )
            detail = str(journal.get("stdout", "") or "").strip()[-1500:]
            raise oauth.ColabErreur(
                f"Échec du démarrage Colab : {etat.splitlines()[0]}\n{detail}".strip()
            )
        dire(
            texte_telechargement(etat, modele["go"])
            or "Installation de llama.cpp sur la machine Colab…"
        )
        time.sleep(12)
    else:
        raise oauth.ColabErreur("La session Colab n'est pas prête après 40 minutes. Réessaie.")
    dire("Test du modèle…")
    if not _serveur_repond():
        raise oauth.ColabErreur(
            "Le serveur llama.cpp Colab répond, mais le modèle attendu est absent."
        )
    oauth._modifier(pret=True, session=nom, modele=cle, modele_lance=cle, quand=time.time())
    dire("Session Colab prête : Gemma 4 26B A4B répond.")


def arreter() -> None:
    """Libere la session Colab gratuite (supprime le runtime)."""
    try:
        if oauth.connecte():
            colab_mcp.appel_outil(
                "delete_runtime", {"name": oauth.NOM_RUNTIME, "allowMissing": True}, timeout=60
            )
    except oauth.ColabErreur as exc:
        journal_systeme.exception("colab_moteur_runtime", exc)
    finally:
        oauth._modifier(session=None, pret=False, modele_lance=None)


def _vider_session() -> None:
    oauth._modifier(session=None, pret=False)


def _normaliser_messages(messages) -> list[dict]:
    """Regroupe les consignes systeme et alterne user/assistant (comme sigma.pyw)."""
    systemes = []
    autres = []
    for m in messages:
        contenu = m.get("content") or ""
        if m.get("role") == "system":
            if contenu.strip():
                systemes.append(contenu)
            continue
        role = "assistant" if m.get("role") == "assistant" else "user"
        if autres and autres[-1]["role"] == role:
            autres[-1]["content"] += "\n\n" + contenu
        else:
            autres.append({"role": role, "content": contenu})
    sortie = []
    if systemes:
        sortie.append({"role": "system", "content": "\n\n".join(systemes)})
    sortie.extend(autres)
    return sortie


def _ajuster_contexte(messages: list[dict], contexte: int) -> list[dict]:
    """Retire les plus anciens echanges pour tenir dans le contexte (~3 caracteres/jeton)."""
    budget = max(2000, (contexte - oauth.JETONS_MAX) * 3)
    systeme = [m for m in messages if m["role"] == "system"]
    autres = [m for m in messages if m["role"] != "system"]
    fixe = sum(len(m["content"]) for m in systeme)
    while len(autres) > 1 and (
        fixe + sum(len(m["content"]) for m in autres) > budget or autres[0]["role"] != "user"
    ):
        autres.pop(0)
    return systeme + autres


def _extraire_reponse(sortie: dict) -> str:
    """Lit la ligne SIGMA_REPONSE ou SIGMA_ERREUR ecrite par le code Colab."""
    texte = str(sortie.get("stdout", "") or "")
    for ligne in texte.splitlines():
        if ligne.startswith("SIGMA_REPONSE:"):
            try:
                contenu = json.loads(ligne[len("SIGMA_REPONSE:") :]).get("content", "")
                return str(contenu or "").strip()
            except ValueError:
                return ""
        if ligne.startswith("SIGMA_ERREUR:"):
            try:
                erreur = json.loads(ligne[len("SIGMA_ERREUR:") :]).get("erreur", "")
            except ValueError:
                erreur = ""
            raise oauth.ColabErreur(
                f"Le modèle Colab n'a pas répondu : {erreur or 'erreur inconnue'}"
            )
    raise oauth.ColabErreur("Réponse du modèle Colab illisible.")


def _code_lancer_flux(ident: str, charge: dict) -> str:
    """Code Colab : lance la generation en flux dans un processus separe."""
    paquet = base64.b64encode(json.dumps(charge, ensure_ascii=False).encode()).decode()
    travail = (
        "import base64, json, pathlib, urllib.request\n"
        f"p = json.loads(base64.b64decode({paquet!r}))\n"
        "D = pathlib.Path('/content/sigma')\n"
        f"T = D / 'reponse_{ident}.txt'\n"
        f"E = D / 'etat_{ident}.json'\n"
        "erreur = ''\n"
        "try:\n"
        "    req = urllib.request.Request(\n"
        f"        'http://127.0.0.1:{oauth.PORT_LLAMA}/v1/chat/completions',\n"
        "        data=json.dumps(p).encode(), headers={'Content-Type': 'application/json'})\n"
        "    with urllib.request.urlopen(req, timeout=280) as r:\n"
        "        with open(T, 'a', encoding='utf-8') as f:\n"
        "            for brut in r:\n"
        "                ligne = brut.decode('utf-8', 'replace').strip()\n"
        "                if not ligne.startswith('data:'):\n"
        "                    continue\n"
        "                data = ligne[5:].strip()\n"
        "                if data == '[DONE]':\n"
        "                    break\n"
        "                d = json.loads(data)\n"
        "                for c in d.get('choices', []):\n"
        "                    delta = c.get('delta', {}).get('content') or ''\n"
        "                    if delta:\n"
        "                        f.write(delta); f.flush()\n"
        "except Exception as e:\n"
        "    erreur = str(e)\n"
        "E.write_text(json.dumps({'fini': True, 'erreur': erreur}, ensure_ascii=False), "
        "encoding='utf-8')\n"
    )
    return (
        "import pathlib, subprocess, sys\n"
        "D = pathlib.Path('/content/sigma'); D.mkdir(parents=True, exist_ok=True)\n"
        f"T = D / 'reponse_{ident}.txt'; E = D / 'etat_{ident}.json'\n"
        "T.write_text('', encoding='utf-8')\n"
        'E.write_text(\'{"fini": false, "erreur": ""}\', encoding=\'utf-8\')\n'
        f"W = D / 'worker_{ident}.py'\n"
        f"W.write_text({travail!r}, encoding='utf-8')\n"
        "subprocess.Popen([sys.executable, str(W)], stdout=subprocess.DEVNULL, "
        "stderr=subprocess.DEVNULL, start_new_session=True)\n"
        "print('SIGMA_DEMARRE')\n"
    )


def _code_lecture_flux(ident: str) -> str:
    """Code Colab : lit le texte deja produit et l'etat de la generation."""
    return (
        "import json, pathlib\n"
        "D = pathlib.Path('/content/sigma')\n"
        f"T = D / 'reponse_{ident}.txt'; E = D / 'etat_{ident}.json'\n"
        "contenu = T.read_text(encoding='utf-8') if T.exists() else ''\n"
        "try:\n"
        "    etat = json.loads(E.read_text(encoding='utf-8'))\n"
        "except Exception:\n"
        "    etat = {'fini': False, 'erreur': ''}\n"
        "print('SIGMA_FLUX:' + json.dumps({'texte': contenu, "
        "'fini': bool(etat.get('fini')), 'erreur': etat.get('erreur', '')}, "
        "ensure_ascii=False))\n"
    )


def _extraire_flux(sortie: dict) -> dict:
    """Lit la ligne SIGMA_FLUX ecrite par le code Colab."""
    texte = str(sortie.get("stdout", "") or "")
    for ligne in texte.splitlines():
        if ligne.startswith("SIGMA_FLUX:"):
            try:
                flux = json.loads(ligne[len("SIGMA_FLUX:") :])
            except ValueError:
                break
            if isinstance(flux, dict):
                return flux
    raise oauth.ColabErreur("Réponse du modèle Colab illisible.")


def _executer_colab(code: str, timeout: float) -> dict:
    """Execute sur Colab et transforme une session perdue en erreur lisible."""
    try:
        return executer(code, timeout=timeout)
    except oauth.ColabErreur as exc:
        texte = str(exc).lower()
        if any(
            x in texte
            for x in (
                "not found",
                "not_found",
                "introuvable",
                "n'existe",
                "arrêt",
                "404",
                "terminated",
            )
        ):
            _vider_session()
            raise oauth.ColabErreur(
                "La session Colab s'est arrêtée. Relance-la dans Réglages → Colab."
            ) from None
        raise


def demander(messages, stop=None, temperature: float = 0.4):
    """Genere la reponse du modele Colab en flux (sans tunnel : via MCP Colab)."""
    if not oauth.session_prete():
        raise oauth.ColabErreur(
            "Session Colab non démarrée. Ouvre Réglages → Colab et clique sur "
            "« Démarrer la session Colab »."
        )
    contexte = oauth.MODELES[oauth.modele_choisi()]["contexte"]
    charge = {
        "model": oauth.MODELE_SERVI,
        "messages": _ajuster_contexte(_normaliser_messages(messages), contexte),
        "max_tokens": oauth.JETONS_MAX,
        "temperature": float(temperature),
        "stream": True,
    }
    ident = uuid.uuid4().hex[:12]
    premier = _executer_colab(_code_lancer_flux(ident, charge), timeout=90)
    if stop is not None and stop.is_set():
        return
    texte_premier = str(premier.get("stdout", "") or "")
    if "SIGMA_REPONSE:" in texte_premier or "SIGMA_ERREUR:" in texte_premier:
        # Ancien format (ou reponse simulee) : une seule sortie complete.
        try:
            contenu = _extraire_reponse(premier)
        except oauth.ColabErreur as exc:
            if "connection refused" in str(exc).lower():
                _vider_session()
                raise oauth.ColabErreur(
                    "Le modèle s'est arrêté sur Colab. Relance la session."
                ) from None
            raise
        if not contenu:
            raise oauth.ColabErreur(
                "Le modèle Colab a renvoyé une réponse vide. Reformule ta demande."
            )
        for morceau in _decouper(contenu):
            if stop is not None and stop.is_set():
                return
            yield morceau
        return
    if "SIGMA_DEMARRE" not in texte_premier:
        raise oauth.ColabErreur("Le modèle Colab n'a pas démarré.")

    debut = time.monotonic()
    envoye = 0
    while True:
        if stop is not None and stop.is_set():
            return
        if time.monotonic() - debut > 320:
            raise oauth.ColabErreur("Le modèle Colab met trop de temps à répondre.")
        sortie = _executer_colab(_code_lecture_flux(ident), timeout=60)
        flux = _extraire_flux(sortie)
        texte = str(flux.get("texte") or "")
        if len(texte) > envoye:
            morceau = texte[envoye:]
            envoye = len(texte)
            yield morceau
        erreur = str(flux.get("erreur") or "")
        if erreur:
            if "connection refused" in erreur.lower():
                _vider_session()
                raise oauth.ColabErreur("Le modèle s'est arrêté sur Colab. Relance la session.")
            raise oauth.ColabErreur(f"Le modèle Colab n'a pas répondu : {erreur}")
        if flux.get("fini"):
            break
        time.sleep(0.35)
    if envoye == 0:
        raise oauth.ColabErreur("Le modèle Colab a renvoyé une réponse vide. Reformule ta demande.")


def _decouper(texte: str, taille: int = 180) -> list[str]:
    """Petits morceaux pour que l'interface s'affiche vite, comme un flux."""
    if not texte:
        return []
    morceaux = []
    courant = ""
    for mot in texte.split(" "):
        ajout = mot if not courant else " " + mot
        if courant and len(courant) + len(ajout) > taille:
            morceaux.append(courant)
            courant = mot
        else:
            courant += ajout
    if courant:
        morceaux.append(courant)
    return morceaux


def statut_texte() -> str:
    """Resume lisible pour la fenetre de reglages."""
    morceaux = []
    morceaux.append("Compte Google : " + ("connecté" if oauth.connecte() else "non connecté"))
    projet = oauth.projet_id()
    morceaux.append("Projet Google Cloud : " + (projet or "non renseigné"))
    morceaux.append("Session Colab : " + ("prête" if oauth.session_prete() else "arrêtée"))
    morceaux.append(
        "Cache Google Drive : " + ("activé" if oauth.cache_drive_actif() else "désactivé")
    )
    morceaux.append("Modèle : " + oauth.MODELES[oauth.modele_choisi()]["nom"])
    return " · ".join(morceaux)
