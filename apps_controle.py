"""Controle securise des applications Windows : ouverture et fermeture."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import permissions

try:
    import psutil
except ImportError:  # pragma: no cover
    psutil = None  # type: ignore[assignment]


# Processus systeme critiques a ne jamais fermer
PROCESSUS_PROTEGES = frozenset(
    {
        "system",
        "system idle process",
        "idle",
        "registry",
        "smss.exe",
        "csrss.exe",
        "wininit.exe",
        "services.exe",
        "lsass.exe",
        "lsaiso.exe",
        "svchost.exe",
        "winlogon.exe",
        "dwm.exe",
        "explorer.exe",
        "fontdrvhost.exe",
        "sihost.exe",
        "taskhostw.exe",
        "ctfmon.exe",
        "conhost.exe",
        "audiodg.exe",
        "spoolsv.exe",
        "searchindexer.exe",
        "msmpeng.exe",
        "securityhealthservice.exe",
        "runtimebroker.exe",
        "shellexperiencehost.exe",
        "startmenuexperiencehost.exe",
        "textinputhost.exe",
        "applicationframehost.exe",
        "wudfhost.exe",
        "memory compression",
    }
)

# Catalogue d'applications courantes : alias -> (commande_lancement, noms_processus)
CATALOGUE_APPS: dict[str, tuple[str, tuple[str, ...]]] = {
    "calculatrice": ("calc.exe", ("CalculatorApp.exe", "calc.exe", "ApplicationFrameHost.exe")),
    "calc": ("calc.exe", ("CalculatorApp.exe", "calc.exe")),
    "bloc-notes": ("notepad.exe", ("notepad.exe",)),
    "bloc notes": ("notepad.exe", ("notepad.exe",)),
    "notepad": ("notepad.exe", ("notepad.exe",)),
    "paint": ("mspaint.exe", ("mspaint.exe",)),
    "explorateur": ("explorer.exe", ("explorer.exe",)),
    "explorateur de fichiers": ("explorer.exe", ("explorer.exe",)),
    "fichiers": ("explorer.exe", ("explorer.exe",)),
    "invite de commandes": ("cmd.exe", ("cmd.exe",)),
    "cmd": ("cmd.exe", ("cmd.exe",)),
    "powershell": ("powershell.exe", ("powershell.exe", "pwsh.exe")),
    "terminal": ("wt.exe", ("WindowsTerminal.exe", "wt.exe")),
    "gestionnaire des taches": ("taskmgr.exe", ("Taskmgr.exe",)),
    "parametres": ("ms-settings:", ("SystemSettings.exe",)),
    "chrome": ("chrome.exe", ("chrome.exe",)),
    "google chrome": ("chrome.exe", ("chrome.exe",)),
    "edge": ("msedge.exe", ("msedge.exe",)),
    "microsoft edge": ("msedge.exe", ("msedge.exe",)),
    "firefox": ("firefox.exe", ("firefox.exe",)),
    "vscode": ("code", ("Code.exe",)),
    "vs code": ("code", ("Code.exe",)),
    "visual studio code": ("code", ("Code.exe",)),
    "word": ("winword.exe", ("WINWORD.EXE",)),
    "excel": ("excel.exe", ("EXCEL.EXE",)),
    "powerpoint": ("powerpnt.exe", ("POWERPNT.EXE",)),
    "outlook": ("olk.exe", ("OUTLOOK.EXE", "olk.exe")),
    "spotify": ("spotify.exe", ("Spotify.exe",)),
    "discord": ("discord.exe", ("Discord.exe",)),
    "vlc": ("vlc.exe", ("vlc.exe",)),
    "obs": ("obs64.exe", ("obs64.exe", "obs32.exe")),
    "steam": ("steam.exe", ("steam.exe",)),
    "telegram": ("telegram.exe", ("Telegram.exe",)),
    "notion": ("notion.exe", ("Notion.exe",)),
    "zoom": ("zoom.exe", ("Zoom.exe",)),
    "teams": ("ms-teams.exe", ("ms-teams.exe", "Teams.exe")),
    "notepad++": ("notepad++.exe", ("notepad++.exe",)),
    "7zip": ("7zFM.exe", ("7zFM.exe",)),
    "snipping tool": ("snippingtool.exe", ("SnippingTool.exe", "ScreenClippingHost.exe")),
    "capture d'ecran": ("ms-screenclip:", ("ScreenClippingHost.exe", "SnippingTool.exe")),
    "lm studio": ("LM Studio.exe", ("LM Studio.exe",)),
}

# Demandes qui ressemblent a des actions mais relevent d'un autre module
_EXCLUSIONS_CIBLE = (
    "une discussion",
    "nouvelle discussion",
    "discussion",
    "une recherche",
    "google maps",
    "maps",
    "carte",
    "un lien",
    "cette fenetre",
    "fenetre",
    "le menu",
    "tout",
    "windows",
    "systeme",
    "pc",
    "ordinateur",
)


def _racines_lecture_apps() -> tuple[str, ...]:
    """Dossiers systeme explicitement autorises en lecture par le manifeste des apps."""
    racines: list[str] = []
    for cle, defaut in (
        ("ProgramData", r"C:\ProgramData"),
        ("APPDATA", ""),
        ("LOCALAPPDATA", ""),
        ("SystemRoot", r"C:\Windows"),
        ("ProgramFiles", r"C:\Program Files"),
        ("ProgramFiles(x86)", r"C:\Program Files (x86)"),
    ):
        valeur = os.environ.get(cle, defaut)
        if valeur:
            racines.append(valeur)
    chemin_env = os.environ.get("PATH", "")
    for dossier in chemin_env.split(os.pathsep):
        if dossier and os.path.isabs(dossier):
            racines.append(dossier)
    propres: list[str] = []
    for racine in racines:
        propre = os.path.abspath(os.path.normpath(racine))
        if propre not in propres:
            propres.append(propre)
    return tuple(propres)


MANIFESTE = permissions.Manifeste(
    lecture=_racines_lecture_apps(),
    ecriture=(),
    reseau=(),
    confirmation=True,
    declare=True,
    base=str(Path(os.environ.get("SystemRoot", r"C:\Windows"))),
)


def autoriser(
    action: str, cible: str = "", confirmation: bool = False, dry_run: bool = False
) -> tuple[bool, str]:
    """Valide une action d'application contre le manifeste explicite."""
    if action not in ("ouvrir", "fermer"):
        return False, f"action d'application refusée : {action}"
    if dry_run:
        if not MANIFESTE.declare:
            return False, "action d'application refusée : aucun manifeste de permissions valide"
        return True, ""
    return permissions.controler(MANIFESTE, "application", cible, confirme=confirmation)


def _lecture_app_autorisee(chemin: str) -> bool:
    if not chemin or chemin.startswith("ms-") or not Path(chemin).is_absolute():
        return True
    ok, _raison = permissions.controler(MANIFESTE, "lecture", chemin, confirme=True)
    return ok


@dataclass(frozen=True)
class IntentionApp:
    action: str  # "ouvrir" ou "fermer"
    cible: str


@dataclass(frozen=True)
class ResultatControleApp:
    ok: bool
    message: str
    requiert_confirmation: bool = False
    cible: str = ""
    nb_processus: int = 0
    hors_catalogue: bool = False


def _sans_accents(texte: str) -> str:
    norm = unicodedata.normalize("NFD", texte.lower().replace("’", "'"))
    return "".join(ch for ch in norm if not unicodedata.combining(ch))


def analyser_demande(question: str) -> IntentionApp | None:
    """Detecte une demande explicite d'ouverture ou de fermeture d'application."""
    if not question or not question.strip():
        return None
    q = question.strip().rstrip(" ?!.")
    q_s = _sans_accents(q)

    # Evite de confondre "ouvre google maps pour Paris" avec une appli
    if re.search(r"\b(google\s*maps|carte|itineraire|trajet)\b", q_s):
        return None

    m_ouvrir = re.match(
        r"(?i)^(?:peux[- ]tu\s+|stp\s+)?(?:ouvre|ouvrir|lance|lancer|demarre|demarrer|execute|executer|open)\s+"
        r"(?:l'application\s+|l'appli\s+|le\s+logiciel\s+|le\s+programme\s+)?(.+)$",
        q,
    )
    if m_ouvrir:
        cible = _nettoyer_cible(m_ouvrir.group(1))
        if _cible_valide(cible):
            return IntentionApp("ouvrir", cible)

    m_fermer = re.match(
        r"(?i)^(?:peux[- ]tu\s+|stp\s+)?(?:ferme|fermer|quitte|quitter|arrete|arreter|tue|tuer|close|kill)\s+"
        r"(?:l'application\s+|l'appli\s+|le\s+logiciel\s+|le\s+programme\s+)?(.+)$",
        q,
    )
    if m_fermer:
        cible = _nettoyer_cible(m_fermer.group(1))
        if _cible_valide(cible):
            return IntentionApp("fermer", cible)

    return None


def _nettoyer_cible(cible: str) -> str:
    s = re.sub(r"(?i)\b(s'il\s+te\s+pla[iî]t|stp|maintenant)\b", "", cible)
    s = re.sub(r"(?i)^(?:l['’]|la\s+|le\s+|les\s+|un\s+|une\s+)", "", s.strip())
    return " ".join(s.split()).strip(" \"'«»")


def _cible_valide(cible: str) -> bool:
    if not cible or len(cible) < 2 or len(cible) > 80:
        return False
    c_s = _sans_accents(cible)
    if c_s in _EXCLUSIONS_CIBLE:
        return False
    # Evite les phrases longues qui ne sont pas des noms d'applis
    if len(cible.split()) > 5:
        return False
    return True


def _chercher_raccourci_menu_demarrer(cible_norm: str) -> Path | None:
    dossiers = [
        Path(os.environ.get("ProgramData", r"C:\ProgramData"))
        / "Microsoft"
        / "Windows"
        / "Start Menu"
        / "Programs",
        Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
    ]
    meilleur: Path | None = None
    for dossier in dossiers:
        if not dossier.exists():
            continue
        try:
            for lnk in dossier.rglob("*.lnk"):
                nom = _sans_accents(lnk.stem)
                if nom == cible_norm:
                    return lnk
                if cible_norm in nom and meilleur is None:
                    meilleur = lnk
        except OSError:
            continue
    return meilleur


def _chercher_app_paths_registre(exe_nom: str) -> str | None:
    if sys.platform != "win32":
        return None
    import winreg

    noms = [exe_nom] if exe_nom.lower().endswith(".exe") else [exe_nom + ".exe", exe_nom]
    racines = (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE)
    for racine in racines:
        for nom in noms:
            cle_path = rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{nom}"
            try:
                with winreg.OpenKey(racine, cle_path) as cle:
                    val, _ = winreg.QueryValueEx(cle, "")
                    if val:
                        return str(val).strip('"')
            except OSError:
                continue
    return None


def resoudre_ouverture(cible: str) -> tuple[str | None, str]:
    """Resout la commande ou le raccourci a lancer pour une cible donnee."""
    c_norm = _sans_accents(cible)
    if c_norm in CATALOGUE_APPS:
        cmd = CATALOGUE_APPS[c_norm][0]
        if cmd.startswith("ms-"):
            return cmd, f"URI système ({cmd})"
        trouve = shutil.which(cmd) or _chercher_app_paths_registre(cmd)
        if trouve and _lecture_app_autorisee(trouve):
            return trouve, f"Catalogue ({Path(trouve).name})"
        # Certaines commandes systeme comme calc.exe / notepad.exe sont dans System32
        sys32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / cmd
        if sys32.exists() and _lecture_app_autorisee(str(sys32)):
            return str(sys32), f"Système ({cmd})"

    which_direct = shutil.which(cible) or shutil.which(cible + ".exe")
    if which_direct and _lecture_app_autorisee(which_direct):
        return which_direct, f"PATH ({Path(which_direct).name})"

    reg = _chercher_app_paths_registre(cible)
    if reg and Path(reg).exists() and _lecture_app_autorisee(reg):
        return reg, f"Registre ({Path(reg).name})"

    lnk = _chercher_raccourci_menu_demarrer(c_norm)
    if lnk and _lecture_app_autorisee(str(lnk)):
        return str(lnk), f"Menu Démarrer ({lnk.stem})"

    return None, "Introuvable"


def ouvrir_application(
    cible: str, dry_run: bool = False, confirmation: bool = False
) -> tuple[bool, str]:
    """Ouvre l'application demandee (ou simule si dry_run=True)."""
    c_norm = _sans_accents(cible)
    if c_norm in ("sigma", "assistant", "sigma barre"):
        return True, "L'assistant **Sigma** est déjà ouvert."

    ok_perm, raison_perm = autoriser("ouvrir", cible, confirmation=confirmation, dry_run=dry_run)
    if not ok_perm:
        return False, f"Action refusée par le manifeste : {raison_perm}."

    chemin, source = resoudre_ouverture(cible)
    if not chemin:
        return False, (
            f"Je n'ai pas trouvé d'application correspondant à **{cible}**.\n"
            "Essaie avec son nom exact (ex. *Calculatrice*, *Bloc-notes*, *Chrome*, *VS Code*, *Spotify*)."
        )

    if dry_run:
        return True, f"[Simulation] Ouverture de **{cible}** via `{chemin}` ({source})."

    try:
        if chemin.startswith("ms-") or chemin.lower().endswith(".lnk"):
            os.startfile(chemin)  # type: ignore[attr-defined]
        else:
            creation_flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
                subprocess, "CREATE_NEW_PROCESS_GROUP", 0
            )
            subprocess.Popen([chemin], creationflags=creation_flags, close_fds=True)
        return (
            True,
            f"Application **{cible}** lancée (`{Path(chemin).name if not chemin.startswith('ms-') else chemin}`).",
        )
    except Exception as exc:
        return False, f"Impossible de lancer **{cible}** : `{exc}`"


def est_processus_protege(pid: int, nom: str, cmdline: list[str] | None = None) -> tuple[bool, str]:
    """Verifie qu'un processus ne doit jamais etre ferme par securite."""
    if pid == os.getpid() or pid <= 4:
        return True, "Processus courant de l'assistant ou du noyau protégé."

    nom_low = (nom or "").lower()
    if nom_low in PROCESSUS_PROTEGES:
        return True, f"Le processus système critique `{nom}` est protégé."

    if cmdline:
        cmd_str = " ".join(cmdline).lower()
        if "sigma.pyw" in cmd_str or "sigma-barre" in cmd_str:
            return True, "L'assistant Sigma ne peut pas se fermer via une commande de terminaison."

    return False, ""


def _noms_processus_cibles(cible: str) -> list[str]:
    c_norm = _sans_accents(cible)
    if c_norm in CATALOGUE_APPS:
        # Retire ApplicationFrameHost.exe de la fermeture automatique pour ne pas fermer d'autres UWP
        return [
            n.lower() for n in CATALOGUE_APPS[c_norm][1] if n.lower() != "applicationframehost.exe"
        ]
    base = c_norm.replace(" ", "")
    return [c_norm + ".exe", base + ".exe", c_norm]


def _collecter_processus_fermeture(cible: str) -> tuple[list, list[tuple[str, str]], str]:
    c_norm = _sans_accents(cible)
    cibles = _noms_processus_cibles(cible)
    candidats = []
    bloques = []

    for proc in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            info = proc.info
            pid = int(info["pid"])
            nom = (info.get("name") or "").strip()
            nom_low = nom.lower()
            stem = nom_low[:-4] if nom_low.endswith(".exe") else nom_low
            correspond = nom_low in cibles or stem in [
                c[:-4] if c.endswith(".exe") else c for c in cibles
            ]
            if not correspond:
                continue
            protege, raison = est_processus_protege(pid, nom, info.get("cmdline"))
            if protege:
                bloques.append((nom, raison))
            else:
                candidats.append(proc)
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    return candidats, bloques, c_norm


def demander_fermeture(pids: set[int]) -> set[int]:
    """Envoie WM_CLOSE (comme un clic sur la croix) ; rend les PID qui avaient une fenetre.

    Rien n'est tue : l'application peut proposer d'enregistrer le travail en cours.
    """
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    rappel = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [rappel, wintypes.LPARAM]
    user32.EnumChildWindows.argtypes = [wintypes.HWND, rappel, wintypes.LPARAM]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    touches: set[int] = set()

    def pid_de(hwnd):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return pid.value

    def fenetre(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        trouves = {pid_de(hwnd)} & pids

        # applis du Store (Calculatrice...) : le processus est dans une fenetre fille
        def fille(enfant, _):
            trouves.update({pid_de(enfant)} & pids)
            return True

        user32.EnumChildWindows(hwnd, rappel(fille), 0)
        if trouves and user32.PostMessageW(hwnd, 0x0010, 0, 0):  # WM_CLOSE
            touches.update(trouves)
        return True

    user32.EnumWindows(rappel(fenetre), 0)
    return touches


def fermer_application(
    cible: str, dry_run: bool = False, force: bool = False, confirmation: bool = False
) -> tuple[bool, str]:
    """Ferme proprement une application ciblee avec verifications de securite."""
    res = fermer_application_detail(cible, dry_run=dry_run, force=force, confirmation=confirmation)
    return res.ok, res.message


def fermer_application_detail(
    cible: str,
    dry_run: bool = False,
    force: bool = False,
    confirmation: bool = False,
) -> ResultatControleApp:
    """Ferme une application ou retourne une demande de confirmation si risque multi-processus."""
    c_norm = _sans_accents(cible)
    ok_perm, raison_perm = autoriser(
        "fermer", cible, confirmation=(confirmation or force), dry_run=dry_run
    )
    if not ok_perm:
        return ResultatControleApp(
            False, f"Action refusée par le manifeste : {raison_perm}.", cible=cible
        )
    if c_norm in ("sigma", "sigma.pyw", "assistant", "moi", "toi"):
        return ResultatControleApp(
            False,
            "Sécurité : je ne peux pas fermer **Sigma** via cette commande. "
            "Utilise le bouton **×** ou `Échap` si tu veux fermer la barre.",
            cible=cible,
        )

    if c_norm in (
        "explorateur",
        "explorateur de fichiers",
        "explorer",
        "explorer.exe",
        "windows",
        "systeme",
    ):
        return ResultatControleApp(
            False,
            "Sécurité : **`explorer.exe`** gère le bureau et la barre des tâches Windows. "
            "Sa fermeture est bloquée pour éviter de perturber le système.",
            cible=cible,
        )

    if psutil is None:
        return ResultatControleApp(
            False,
            "Le module `psutil` est requis pour fermer une application en toute sécurité.",
            cible=cible,
        )

    candidats, bloques, c_norm = _collecter_processus_fermeture(cible)
    if not candidats:
        if bloques:
            return ResultatControleApp(
                False, f"Action bloquée par sécurité : {bloques[0][1]}", cible=cible
            )
        return ResultatControleApp(
            False,
            f"Aucune application en cours d'exécution trouvée pour **{cible}**.",
            cible=cible,
        )

    noms = sorted({p.info.get("name", "?") for p in candidats})
    hors_catalogue = c_norm not in CATALOGUE_APPS
    multi_processus = len(candidats) > 2

    if not force and (hors_catalogue or multi_processus):
        raisons = []
        if multi_processus:
            raisons.append(
                f"**{len(candidats)} processus** actifs (plusieurs fenêtres ou onglets peuvent être ouverts)"
            )
        if hors_catalogue:
            raisons.append("application absente du catalogue connu")
        detail = " et ".join(raisons)
        msg = (
            f"Confirmation requise avant de fermer **{cible}** (`{', '.join(noms)}`) :\n"
            f"- {detail}.\n\n"
            "Veux-tu confirmer la fermeture ?"
        )
        return ResultatControleApp(
            False,
            msg,
            requiert_confirmation=True,
            cible=cible,
            nb_processus=len(candidats),
            hors_catalogue=hors_catalogue,
        )

    if dry_run:
        return ResultatControleApp(
            True,
            f"[Simulation] {len(candidats)} processus ciblé(s) pour **{cible}** : {', '.join(noms)}.",
            cible=cible,
            nb_processus=len(candidats),
            hors_catalogue=hors_catalogue,
        )

    if sys.platform == "win32":
        touches = demander_fermeture({p.pid for p in candidats})
    else:
        touches = set()
        for proc in candidats:
            try:
                proc.terminate()
                touches.add(proc.pid)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

    if touches:
        return ResultatControleApp(
            True,
            f"Fermeture demandée pour **{cible}** (`{', '.join(noms)}`). "
            "Si un travail n'est pas enregistré, l'application te le demandera.",
            cible=cible,
            nb_processus=len(touches),
            hors_catalogue=hors_catalogue,
        )
    return ResultatControleApp(
        False,
        f"**{cible}** n'a aucune fenêtre à fermer (arrière-plan ou droits insuffisants). "
        "Je ne force pas l'arrêt, pour ne rien perdre.",
        cible=cible,
    )


def executer_demande(
    question: str, dry_run: bool = False, force: bool = False
) -> ResultatControleApp | None:
    """Point d'entree structure pour le controle des applications."""
    intent = analyser_demande(question)
    if not intent:
        return None
    # « lance une recherche sur Mars » n'est pas une application : au modele de repondre
    c_norm = _sans_accents(intent.cible)
    if (
        intent.action == "ouvrir"
        and c_norm not in CATALOGUE_APPS
        and len(c_norm.split()) >= 3
        and not resoudre_ouverture(intent.cible)[0]
    ):
        return None
    # « quitte ou double, explique » : une longue suite de mots sans processus
    # correspondant est une phrase, pas une application a fermer
    if (
        intent.action == "fermer"
        and c_norm not in CATALOGUE_APPS
        and len(c_norm.split()) >= 3
        and not fermer_application_detail(intent.cible, dry_run=True).ok
    ):
        return None
    if intent.action == "ouvrir":
        ok, msg = ouvrir_application(intent.cible, dry_run=dry_run, confirmation=True)
        return ResultatControleApp(ok, msg, cible=intent.cible)
    return fermer_application_detail(intent.cible, dry_run=dry_run, force=force, confirmation=True)


def repondre(question: str, dry_run: bool = False, force: bool = False) -> str | None:
    """Execute l'action d'ouverture ou de fermeture si detectee."""
    res = executer_demande(question, dry_run=dry_run, force=force)
    return res.message if res else None


def verifier_integrite() -> tuple[bool, str]:
    """Auto-test non destructif au demarrage."""
    if psutil is None:
        return False, "Module psutil manquant"
    ok_prot, _ = est_processus_protege(os.getpid(), "python.exe", ["python.exe", "sigma.pyw"])
    ok_sys, _ = est_processus_protege(999999, "explorer.exe", [])
    if not (ok_prot and ok_sys):
        return False, "Échec protection des processus critiques"
    i1 = analyser_demande("ouvre la calculatrice")
    i2 = analyser_demande("ferme bloc-notes")
    if not i1 or i1.action != "ouvrir" or not i2 or i2.action != "fermer":
        return False, "Échec parseur de commandes d'applications"
    return True, "Contrôle d'applications (ouverture/fermeture sécurisée) opérationnel"
