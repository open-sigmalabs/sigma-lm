"""Utilitaires de demande et de police pour sigma.pyw."""

from __future__ import annotations
import journal

import json
import re
import urllib.request

from PySide6.QtGui import QFont

from config import URL, avec_identite
from interface import POLICE
import reseau
import serveur_local
from theme import c


_MOTIF_PASSAGER = re.compile(
    r"timed out|timeout|\b429\b|overload|queue max_wait|satur|temporar|"
    r"\b50[0234]\b|Bad Gateway|Service Unavailable|RemoteDisconnected|"
    r"Remote end closed|Connection reset|Connection aborted|BrokenPipe|"
    r"WinError 10054|WinError 10053",
    re.I,
)


def erreur_passagere(erreur) -> bool:
    """Vrai si l'erreur en ligne peut disparaitre en reessayant une fois."""
    return bool(_MOTIF_PASSAGER.search(str(erreur or "")))


def demarrer_secours_local(utiliser_cloud: bool, force: bool = False) -> None:
    """Bascule transparente : relance serveur_local si le cloud est degrade."""
    if not utiliser_cloud and (force or reseau.circuit_ouvert() or reseau.coupe()):
        try:
            serveur_local.demarrer_en_fond()
        except Exception as exc:
            journal.exception("sigma_demande_secours", exc)


def verifier_circuit_api() -> None:
    if reseau.circuit_ouvert():
        raise RuntimeError("circuit API ouvert (timeouts répétés) : bascule locale")


def arreter_si_timeout_api(exc: Exception) -> None:
    """Un timeout API ouvre/compte le circuit et bascule tout de suite en local."""
    if reseau.est_timeout(exc):
        reseau.signaler_timeout()
        raise exc


def normaliser_messages(messages):
    """Fusionne les messages de meme role : Gemma exige user et assistant alternes.

    Les messages systeme (consigne, memoire, skill, lecon) sont regroupes en un seul
    en tete, puis les messages user ou assistant qui se suivent sont colles.
    """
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


def _demander_local(messages, stop, modele, temperature=0.4):
    """Genere la reponse morceau par morceau avec le serveur local seulement."""
    effectif = serveur_local.modele_servi(0.5) or modele
    messages = avec_identite(messages, effectif)
    body = json.dumps(
        {
            "model": modele,
            "messages": normaliser_messages(messages),
            "max_tokens": 1500,
            "temperature": temperature,
            "repeat_penalty": 1.1,  # limite les redites des petits modeles
            "stream": True,
        }
    ).encode("utf-8")
    req = urllib.request.Request(URL, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:  # 1er chargement du modele long
        for ligne in r:
            if stop.is_set():
                return
            ligne = ligne.decode("utf-8", "replace").strip()
            if not ligne.startswith("data:"):
                continue
            contenu = ligne[5:].strip()
            if contenu == "[DONE]":
                return
            data = json.loads(contenu)
            if "error" in data:
                raise RuntimeError(data["error"])
            for choix in data.get("choices", []):
                morceau = choix.get("delta", {}).get("content")
                if morceau:
                    yield morceau


def charger_police(app):
    police = QFont(POLICE)
    # Segoe UI partout (0.0.5) ; sur les autres systemes (tests, captures), une police sans empattement
    police.setFamilies([POLICE, "Inter", "Noto Sans", "DejaVu Sans", "Arial"])
    police.setPixelSize(15)
    app.setFont(police)
    # infobulles : meme style que les cartes (fond de surface, contour fin)
    app.setStyleSheet(
        c(
            "QToolTip { background: #f0f2f5; color: #1f1f1f; border: 1px solid #d5d9de; "
            "border-radius: 8px; padding: 4px 12px; font-size: 12px; }"
        )
    )
