"""Fil de generation en ligne : NVIDIA avec la cle de l'utilisateur, sinon service gratuit."""

import re
import time

import pseudonymisation
import reseau
import routeur_libre
import routeur_nim
from sigma_demande import arreter_si_timeout_api, erreur_passagere, verifier_circuit_api


def repondre(fen, messages, file, stop, temperature, table, mesure):
    """Envoie les morceaux dans `file` ; `mesure` recoit le modele et la longueur."""
    verifier_circuit_api()
    cle = fen.cle_nim()
    sans_notes = fen._preparer_envoi(messages)
    rein = pseudonymisation.Reinjecteur(table) if table is not None else None
    if not cle and fen.cloud_libre():
        mesure["modele"], mesure["longueur"] = routeur_libre.repondre(
            sans_notes, stop, temperature, rein, file.put, fen.cloud_kilo(), fen.tor_coche()
        )
    else:
        _repondre_nvidia(fen, sans_notes, cle, file, stop, temperature, rein, mesure)
    if not stop.is_set():
        reseau.signaler_succes()


def _repondre_nvidia(fen, sans_notes, cle, file, stop, temperature, rein, mesure):
    choix = None if fen.modele_nim in ("", "auto") else fen.modele_nim
    image = routeur_nim._a_image(sans_notes)
    # 5.8 : le 550B, sauf vision ; repli generaliste garde pour la session
    forcee = getattr(fen, "_categorie_nim", None)
    secours = "generaliste" if getattr(fen, "_profond_secours", False) else "profond"
    categorie = None if image else forcee or secours
    for essai in range(3):
        mesure["modele"] = choix or routeur_nim.modele_pour(categorie or "generaliste")
        texte_recu = False
        try:
            for morceau in routeur_nim.demander_nim(
                sans_notes,
                stop,
                cle,
                choix,
                temperature=temperature,
                categorie=categorie,
            ):
                texte_recu = True
                affiche = rein.pousser(morceau) if rein else morceau
                mesure["longueur"] += len(affiche or "")
                file.put(("texte", affiche))
            # fin du flux : un jeton coupe n'est jamais affiche
            if rein and (reste := rein.vider()):
                mesure["longueur"] += len(reste)
                file.put(("texte", reste))
            return
        except Exception as exc:
            arreter_si_timeout_api(exc)
            refus = bool(re.search(r"HTTP (401|403)|Autorisation NVIDIA|API key", str(exc)))
            repli = categorie == "profond" and not choix and not forcee and not refus
            if essai < 2 and not texte_recu and not stop.is_set() and repli:
                categorie = "generaliste"  # 550B degrade, absent ou en erreur
                fen._profond_secours = True
                continue
            if essai == 0 and not texte_recu and not stop.is_set() and erreur_passagere(exc):
                time.sleep(1.5)  # laisse passer une surcharge passagere
                if stop.is_set():
                    return
                continue
            raise
