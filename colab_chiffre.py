"""Chiffrement des echanges entre ce PC et la machine Colab.

X25519 + HKDF-SHA256 + AES-256-GCM. La machine Colab garde sa cle privee ; Sigma
n'en recoit que la cle publique et tire une cle neuve a chaque question. Le code
envoye a Colab, les sorties du noyau et les fichiers ecrits sur la machine ne
contiennent donc que du texte chiffre.

Limite : Google heberge la machine. Le modele y lit la question en clair, en
memoire. Ce chiffrement protege le trajet, les journaux d'execution et le disque,
pas contre quelqu'un qui controle la machine.
"""

from __future__ import annotations

import base64
import json
import os

CONTEXTE = b"sigma/colab/v1"


def _b64(octets: bytes) -> str:
    return base64.b64encode(octets).decode()


def _deriver(prive, publique_brute: bytes) -> bytes:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PublicKey
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF

    partage = prive.exchange(X25519PublicKey.from_public_bytes(publique_brute))
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=CONTEXTE).derive(partage)


def chiffrer_demande(cle_serveur: str, ident: str, charge: dict) -> tuple[bytes, dict]:
    """Rend (cle de session, paquet a envoyer). La cle reste sur ce PC."""
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    prive = X25519PrivateKey.generate()
    cle = _deriver(prive, base64.b64decode(cle_serveur))
    nonce = os.urandom(12)
    clair = json.dumps(charge, ensure_ascii=False).encode()
    paquet = {
        "pub": _b64(prive.public_key().public_bytes_raw()),
        "nonce": _b64(nonce),
        "donnees": _b64(AESGCM(cle).encrypt(nonce, clair, f"demande:{ident}".encode())),
    }
    return cle, paquet


def dechiffrer(cle: bytes, bloc: str, etiquette: str) -> str:
    """Dechiffre un bloc venu de Colab. Leve une exception s'il a ete modifie."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    octets = base64.b64decode(bloc)
    return AESGCM(cle).decrypt(octets[:12], octets[12:], etiquette.encode()).decode("utf-8")


def code_cle_serveur() -> str:
    """Code Colab : cree la paire de cles si besoin et affiche la cle publique."""
    return (
        "import base64, os, pathlib\n"
        "from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey\n"
        "D = pathlib.Path('/content/sigma'); D.mkdir(parents=True, exist_ok=True)\n"
        "K = D / 'cle_x25519'\n"
        "if not K.exists():\n"
        "    fd = os.open(K, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)\n"
        "    os.write(fd, X25519PrivateKey.generate().private_bytes_raw())\n"
        "    os.close(fd)\n"
        "pub = X25519PrivateKey.from_private_bytes(K.read_bytes()).public_key()\n"
        "print('SIGMA_CLE:' + base64.b64encode(pub.public_bytes_raw()).decode())\n"
    )


def code_travail(ident: str, paquet: dict, port: int) -> str:
    """Programme Colab : dechiffre la question, interroge le modele, chiffre la reponse."""
    return f"""import base64, json, os, pathlib, urllib.request
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
D = pathlib.Path('/content/sigma')
T = D / 'reponse_{ident}.txt'
E = D / 'etat_{ident}.json'
n = 0
erreur = ''
fin = ''
def chiffrer(texte, etiquette):
    nonce = os.urandom(12)
    return base64.b64encode(nonce + aes.encrypt(nonce, texte.encode(), etiquette.encode())).decode()
try:
    try:
        p = {paquet!r}
        prive = X25519PrivateKey.from_private_bytes((D / 'cle_x25519').read_bytes())
        partage = prive.exchange(X25519PublicKey.from_public_bytes(base64.b64decode(p['pub'])))
        aes = AESGCM(HKDF(algorithm=hashes.SHA256(), length=32, salt=None,
                          info={CONTEXTE!r}).derive(partage))
        demande = aes.decrypt(base64.b64decode(p['nonce']), base64.b64decode(p['donnees']),
                              b'demande:{ident}')
    except Exception:
        raise RuntimeError('SIGMA_CLE_PERIMEE')
    req = urllib.request.Request(
        'http://127.0.0.1:{port}/v1/chat/completions',
        data=demande, headers={{'Content-Type': 'application/json'}})
    with urllib.request.urlopen(req, timeout=280) as r:
        with open(T, 'a', encoding='ascii') as f:
            for brut in r:
                ligne = brut.decode('utf-8', 'replace').strip()
                if not ligne.startswith('data:'):
                    continue
                data = ligne[5:].strip()
                if data == '[DONE]':
                    break
                for c in json.loads(data).get('choices', []):
                    delta = c.get('delta', {{}}).get('content') or ''
                    if delta:
                        f.write(chiffrer(delta, 'reponse:{ident}:%d' % n) + '\\n'); f.flush()
                        n += 1
    fin = chiffrer('fin', 'fin:{ident}:%d' % n)
except Exception as e:
    erreur = str(e)
E.write_text(json.dumps({{'fini': True, 'erreur': erreur, 'fin': fin}}), encoding='utf-8')
"""
