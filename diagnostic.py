"""`sigma --verif` : controle de l'installation sans ouvrir la fenetre.

Lecture seule : ne change aucun fichier, aucun reglage, n'envoie aucune donnee. Affiche
la version, les fichiers cles, les reglages, la presence (jamais la valeur) de la cle
NVIDIA, les modeles locaux, la memoire, la corbeille et l'acces reseau utile.
Les textes sortent dans la langue choisie dans Sigma (anglais par defaut).

Code de sortie : 0 si aucun ECHEC ; 1 s'il y a au moins un ECHEC (ou un ATTENTION avec
`--strict`). `--sans-reseau` coupe tout acces externe : le test reseau est alors « coupé ».

Pas de widgets Qt ici : `QtCore` seulement, pour lire la langue et les reglages.
"""

from __future__ import annotations

import os
import socket
import sqlite3
import sys
import urllib.request
from pathlib import Path

import reseau

OK, ATTENTION, ECHEC = "OK", "ATTENTION", "ECHEC"
FICHIERS_CLES = (
    "sigma.pyw",
    "config.py",
    "interface.py",
    "mise_a_jour.py",
    "filtre_sensible.py",
    "en_ligne.py",
    "design.py",
    "palette.py",
    "journal.py",
    "audit_reseau.py",
    "rapport_support.py",
    "choix_modele.py",
    "dialogue_base.py",
    "dialogue_accueil.py",
    "dialogue_colab.py",
    "dialogue_statut.py",
    "barre_texte.py",
    "barre_disposition.py",
    "barre_peinture.py",
    "barre_voix.py",
    "barre_envoi.py",
    "barre_reponse.py",
    "requirements.txt",
    "LICENSE",
)
HOTES_RESEAU = (("api.github.com", "mises à jour"),)
URL_LOCAL = "http://127.0.0.1:1234/v1/models"

_EN = {
    "Contrôle de Sigma": "Sigma check",
    "Version": "Version",
    "Fichiers de Sigma": "Sigma files",
    "Fichiers de Sigma : tous présents ({n})": "Sigma files: all present ({n})",
    "Fichiers manquants : {liste}": "Missing files: {liste}",
    "Réglages": "Settings",
    "Réglages : lisibles ({n} valeur(s), langue : {code})": "Settings: readable ({n} value(s), language: {code})",
    "Réglages : illisibles ou en erreur": "Settings: unreadable or in error",
    "Clé NVIDIA": "NVIDIA key",
    "Clé NVIDIA : présente": "NVIDIA key: present",
    "Clé NVIDIA : absente : seuls les modèles locaux sont utilisés": "NVIDIA key: absent: only local models are used",
    "Clé NVIDIA : présente dans les réglages mais illisible": "NVIDIA key: present in settings but unreadable",
    "Modèle local": "Local model",
    "Modèle local : {n} installé(s)": "Local model: {n} installed",
    "Modèle local : aucun modèle installé : installe-en un depuis Réglages → Modèles": "Local model: none installed: install one from Settings → Models",
    "Serveur local": "Local server",
    "Serveur local : répond sur 127.0.0.1:1234": "Local server: answers on 127.0.0.1:1234",
    "Serveur local : ne répond pas sur 127.0.0.1:1234 (LM Studio ou llama.cpp arrêté ?)": "Local server: no answer on 127.0.0.1:1234 (LM Studio or llama.cpp stopped?)",
    "Mémoire": "Memory",
    "Mémoire : dossier absent (créé à la première note) : {chemin}": "Memory: folder missing (created at the first note): {chemin}",
    "Mémoire : dossier lisible ({n} note(s))": "Memory: folder readable ({n} note(s))",
    "Mémoire : index illisible": "Memory: index unreadable",
    "Corbeille": "Trash",
    "Corbeille : vide": "Trash: empty",
    "Corbeille : {n} ligne(s)": "Trash: {n} line(s)",
    "Réseau": "Network",
    "Réseau : coupé (--sans-reseau) : aucun accès externe": "Network: cut off (--sans-reseau): no external access",
    "Réseau : GitHub joignable": "Network: GitHub reachable",
    "Réseau : GitHub injoignable : {raison}": "Network: GitHub unreachable: {raison}",
    "Résultat : aucun problème": "Result: no problem",
    "Résultat : {n} point(s) à voir, aucun blocage.": "Result: {n} point(s) to check, no blocker.",
    "Résultat : {n} problème(s) à corriger.": "Result: {n} problem(s) to fix.",
    "ATTENTION": "WARNING",
}


def _sans_erreur(etat) -> bool:
    """Vrai si l'etat de QSettings est « NoError » (PySide6 : enum ; tests : 0)."""
    try:
        from PySide6.QtCore import QSettings

        return etat == QSettings.NoError or etat == 0
    except Exception:
        return etat == 0


def t(texte: str, lg: str = "fr", **valeurs) -> str:
    base = _EN.get(texte, texte) if lg == "en" else texte
    try:
        return base.format(**valeurs) if valeurs else base
    except Exception:
        return base


def _reglages():
    from PySide6.QtCore import QSettings

    return QSettings("Sigma", "barre")


def _cle_presente(reglages) -> tuple[bool, bool]:
    """(presente, lisible) sans jamais lire ni afficher la valeur en clair."""
    valeur = ""
    try:
        valeur = str(reglages.value("nim_api_key", "") or "")
    except Exception:
        return False, False
    if valeur.strip():
        try:
            import securite

            securite.reveler(valeur)
            return True, True
        except Exception:
            return True, False
    if os.environ.get("NVIDIA_API_KEY", "").strip() or os.environ.get("NIM_API_KEY", "").strip():
        return True, True
    try:
        import chemins

        env = chemins.DOSSIER_APP / ".env"
        if env.exists() and (
            "NVIDIA_API_KEY=" in env.read_text(encoding="utf-8", errors="ignore")
            or "NIM_API_KEY=" in env.read_text(encoding="utf-8", errors="ignore")
        ):
            return True, True
    except OSError:
        pass
    return False, True


def _joignable(hote: str, delai: float = 2.0) -> bool:
    try:
        with socket.create_connection((hote, 443), timeout=delai):
            return True
    except OSError:
        return False


def _serveur_repond(delai: float = 1.0):
    try:
        with urllib.request.urlopen(URL_LOCAL, timeout=delai):
            return True
    except Exception:
        return False


def controler(
    lg: str = "fr",
    racine=None,
    vault=None,
    dossier_modeles=None,
    reglages=None,
    serveur_local=None,
    joignable=None,
    cle=None,
):
    """Rend la liste [(statut, texte localise)] ; ne modifie rien."""
    lignes = []
    racine = Path(racine) if racine else Path(__file__).resolve().parent
    try:
        import config

        version = config.VERSION
    except Exception:
        version = "?"
    lignes.append(
        (
            OK,
            t("Version", lg) + f" : {version}" if lg == "fr" else t("Version", lg) + f": {version}",
        )
    )

    manquants = [nom for nom in FICHIERS_CLES if not (racine / nom).exists()]
    if manquants:
        lignes.append((ECHEC, t("Fichiers manquants : {liste}", lg, liste=", ".join(manquants))))
    else:
        lignes.append((OK, t("Fichiers de Sigma : tous présents ({n})", lg, n=len(FICHIERS_CLES))))

    if reglages is None:
        try:
            reglages = _reglages()
        except Exception:
            reglages = None
    if reglages is not None:
        try:
            etat = reglages.status()
            nb = len(reglages.allKeys())
            if _sans_erreur(etat):
                code_lg = str(reglages.value("langue", "en") or "en")
                lignes.append(
                    (
                        OK,
                        t(
                            "Réglages : lisibles ({n} valeur(s), langue : {code})",
                            lg,
                            n=nb,
                            code=code_lg,
                        ),
                    )
                )
            else:
                lignes.append((ECHEC, t("Réglages : illisibles ou en erreur", lg)))
        except Exception:
            lignes.append((ECHEC, t("Réglages : illisibles ou en erreur", lg)))
        presente, lisible = _cle_presente(reglages)
    else:
        lignes.append((ECHEC, t("Réglages : illisibles ou en erreur", lg)))
        presente, lisible = False, True
    if cle is not None:
        presente, lisible = bool(cle), True
    if not presente:
        lignes.append(
            (ATTENTION, t("Clé NVIDIA : absente : seuls les modèles locaux sont utilisés", lg))
        )
    elif not lisible:
        lignes.append((ECHEC, t("Clé NVIDIA : présente dans les réglages mais illisible", lg)))
    else:
        lignes.append((OK, t("Clé NVIDIA : présente", lg)))

    try:
        import modeles_locaux

        dossier = Path(dossier_modeles) if dossier_modeles else modeles_locaux.DOSSIER_MODELES
        modeles = [m for m in modeles_locaux.MODELES if modeles_locaux.est_present(m, dossier)]
        if modeles:
            lignes.append((OK, t("Modèle local : {n} installé(s)", lg, n=len(modeles))))
        else:
            lignes.append(
                (
                    ATTENTION,
                    t(
                        "Modèle local : aucun modèle installé : installe-en un depuis Réglages → Modèles",
                        lg,
                    ),
                )
            )
    except Exception:
        lignes.append(
            (
                ATTENTION,
                t(
                    "Modèle local : aucun modèle installé : installe-en un depuis Réglages → Modèles",
                    lg,
                ),
            )
        )

    repond = serveur_local() if callable(serveur_local) else _serveur_repond()
    if repond:
        lignes.append((OK, t("Serveur local : répond sur 127.0.0.1:1234", lg)))
    else:
        lignes.append(
            (
                ATTENTION,
                t(
                    "Serveur local : ne répond pas sur 127.0.0.1:1234 (LM Studio ou llama.cpp arrêté ?)",
                    lg,
                ),
            )
        )

    try:
        import memoire_obsidian

        dossier_memoire = Path(vault) if vault else memoire_obsidian.VAULT
    except Exception:
        dossier_memoire = Path(vault) if vault else (racine / "Memoire")
    if not dossier_memoire.exists():
        lignes.append(
            (
                OK,
                t(
                    "Mémoire : dossier absent (créé à la première note) : {chemin}",
                    lg,
                    chemin=str(dossier_memoire),
                ),
            )
        )
    else:
        try:
            notes = len(list(dossier_memoire.glob("*.md")))
            base = dossier_memoire / ".memoire.db"
            if base.exists():
                conn = sqlite3.connect(f"file:{base}?mode=ro", uri=True, timeout=1.0)
                conn.execute("SELECT name FROM sqlite_master LIMIT 1").fetchall()
                conn.close()
            lignes.append((OK, t("Mémoire : dossier lisible ({n} note(s))", lg, n=notes)))
        except Exception:
            lignes.append((ECHEC, t("Mémoire : index illisible", lg)))
    corbeille = dossier_memoire / ".corbeille.md"
    try:
        if corbeille.exists():
            n = sum(1 for _ in corbeille.open(encoding="utf-8", errors="ignore"))
            lignes.append((OK, t("Corbeille : {n} ligne(s)", lg, n=n)))
        else:
            lignes.append((OK, t("Corbeille : vide", lg)))
    except OSError:
        lignes.append((OK, t("Corbeille : vide", lg)))

    if reseau.coupe():
        lignes.append((OK, t("Réseau : coupé (--sans-reseau) : aucun accès externe", lg)))
    else:
        try:
            ok = (
                joignable("api.github.com") if callable(joignable) else _joignable("api.github.com")
            )
            if ok:
                lignes.append((OK, t("Réseau : GitHub joignable", lg)))
            else:
                lignes.append(
                    (
                        ATTENTION,
                        t(
                            "Réseau : GitHub injoignable : {raison}",
                            lg,
                            raison="délai" if lg == "fr" else "timeout",
                        ),
                    )
                )
        except Exception as err:
            lignes.append(
                (ATTENTION, t("Réseau : GitHub injoignable : {raison}", lg, raison=str(err)[:60]))
            )
    return lignes


def code_sortie(lignes, strict: bool = False) -> int:
    for statut, _texte in lignes:
        if statut == ECHEC:
            return 1
    if strict and any(statut == ATTENTION for statut, _ in lignes):
        return 1
    return 0


def rediger(lignes, lg: str = "fr", strict: bool = False) -> str:
    titre = t("Contrôle de Sigma", lg)
    sortie = [titre, ""]
    for statut, texte in lignes:
        etiquette = t(statut, lg) if statut == ATTENTION else statut
        sortie.append(f"[{etiquette}] {texte}")
    echecs = sum(1 for statut, _ in lignes if statut == ECHEC)
    attentions = sum(1 for statut, _ in lignes if statut == ATTENTION)
    sortie.append("")
    if echecs:
        sortie.append(t("Résultat : {n} problème(s) à corriger.", lg, n=echecs))
    elif strict and attentions:
        sortie.append(t("Résultat : {n} point(s) à voir, aucun blocage.", lg, n=attentions))
    elif attentions:
        sortie.append(t("Résultat : {n} point(s) à voir, aucun blocage.", lg, n=attentions))
    else:
        sortie.append(t("Résultat : aucun problème", lg))
    return "\n".join(sortie)


def _afficher(texte: str) -> None:
    """Ecrit sur la console. L'executable sans console n'a pas de sortie standard : on
    s'accroche a la console de l'appelant (Windows), sinon on ecrit `verification.txt`."""
    if sys.stdout is None and sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.kernel32.AttachConsole(-1)
            sys.stdout = open("CONOUT$", "w", encoding="utf-8")
        except Exception:
            sys.stdout = None
    if sys.stdout is None:
        try:
            import chemins

            (chemins.DOSSIER_APP / "verification.txt").write_text(texte, encoding="utf-8")
        except OSError:
            pass
        return
    # Console en cp1252 (exe sans console, sortie redirigee) : ne pas planter sur « → ».
    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass
    try:
        print(texte)
    except UnicodeEncodeError:
        data = (texte + "\n").encode(sys.stdout.encoding or "utf-8", errors="replace")
        tampon = getattr(sys.stdout, "buffer", None)
        if tampon is not None:
            tampon.write(data)
            tampon.flush()
        else:
            sys.stdout.write(data.decode("ascii", errors="replace"))


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    lg = None
    strict = "--strict" in argv
    if "--fr" in argv:
        lg = "fr"
    elif "--en" in argv:
        lg = "en"
    if "--sans-reseau" in argv:
        reseau.couper()
    if lg is None:
        try:
            reglages = _reglages()
            lg = str(reglages.value("langue", "en") or "en")
        except Exception:
            lg = "en"
    if lg not in ("fr", "en"):
        lg = "en"
    lignes = controler(lg)
    _afficher(rediger(lignes, lg, strict))
    return code_sortie(lignes, strict)


if __name__ == "__main__":
    raise SystemExit(main())
