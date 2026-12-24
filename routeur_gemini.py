"""Routage intelligent local vs Gemini, detection de complexite, suivi de quota
et resolution de cible pour les actions rapides.
"""

from __future__ import annotations
import journal

import json
import os
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

import securite


# limites gratuites indicatives (fin 2026) : verifie les tiennes dans AI Studio
MODELE_GEMINI_DEFAUT = "gemini-3.5-flash-lite"
RPM_DEFAUT = 15
RPD_DEFAUT = 500
FENETRE_MINUTE = 60.0
AGE_PRESSE_PAPIERS_RECENT = 180.0  # secondes


def _sans_accents(texte: str) -> str:
    """Minuscules, sans accents, apostrophes droites, espaces simples."""
    norm = unicodedata.normalize("NFD", texte.lower().replace("’", "'").replace("‘", "'"))
    return " ".join("".join(ch for ch in norm if not unicodedata.combining(ch)).split())


def chemin_quota_defaut() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "SigmaBarre"
    return base / "gemini_quota.json"


# ---------------------------------------------------------------------------
# 1. Detection de complexite (code complexe & texte complexe)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class AnalyseComplexite:
    est_complexe: bool
    categorie: str  # "simple", "code_complexe", "texte_complexe"
    score: int
    raisons: tuple[str, ...] = ()

    @property
    def resume(self) -> str:
        if not self.est_complexe:
            return "Tâche standard (mode local)"
        etiquette = "Code complexe" if self.categorie == "code_complexe" else "Texte complexe"
        detail = ", ".join(self.raisons[:3])
        return f"{etiquette} détecté ({detail})" if detail else f"{etiquette} détecté"


_MOTIFS_CODE = (
    r"```",
    r"(?m)^\s*(?:def|class|async\s+def|import|from\s+\S+\s+import)\b",
    r"(?m)^\s*(?:function|const|let|var|export|interface|type|enum)\b",
    r"(?m)^\s*(?:public|private|protected|static|void|struct|impl|fn)\b",
    r"\b(?:SELECT|INSERT\s+INTO|UPDATE|DELETE\s+FROM|CREATE\s+TABLE)\b",
    r"Traceback\s+\(most recent call last\)",
    r"(?m)^\s*(?:try|except|catch|finally)\s*[:{]",
    r"=>|\{\s*$|\}\s*(?:else|catch)?",
)

# Notation asymptotique : O(n), O(log n), O(n log n), O(n²), O(2^n), Θ(n)...
# Les parentheses sont echappees (o\(n) : non echappee, « o(n » serait un groupe.
_MOTIF_COMPLEXITE_ALGO = re.compile(
    r"(?<![A-Za-z0-9_])[OoΘθΩω]\s*\(\s*"
    r"(?:1|[nmk]|log\s*[nmk]|[nmk]\s*log\s*[nmk]|[nmk]\s*(?:\^|\*\*)?\s*[2-9²³]"
    r"|2\s*\^\s*[nmk]|[nmk]!)\s*\)"
)

_MOTS_CLES_CODE_AVANCE = (
    "architecture",
    "refactor",
    "optimis",
    "debogu",
    "debug",
    "algorithme",
    "concurrence",
    "asynchron",
    "threading",
    "multiprocess",
    "microservice",
    "securite",
    "vulnerabilit",
    "regex",
    "expression reguliere",
    "requete sql",
    "jointure",
    "complexite",
    "design pattern",
    "tests unitaires",
    "pipeline",
)

_MOTS_CLES_TEXTE_AVANCE = (
    "analyse approfondie",
    "dissertation",
    "plan detaille",
    "synthese",
    "argumente",
    "comparatif",
    "juridique",
    "contrat",
    "reglementaire",
    "scientifique",
    "academique",
    "these",
    "bibliographie",
    "critique detaillee",
    "etude de cas",
    "cahier des charges",
    "rapport complet",
)


def detecter_complexite(texte: str, contexte_action: str | None = None) -> AnalyseComplexite:
    """Detecte automatiquement les codes complexes et textes complexes."""
    contenu = (texte or "").strip()
    if not contenu:
        return AnalyseComplexite(False, "simple", 0, ())

    lignes = contenu.splitlines()
    nb_lignes = len(lignes)
    nb_mots = len(contenu.split())
    nb_cars = len(contenu)
    c_s = _sans_accents(contenu)

    # --- Analyse code ---
    score_code = 0
    raisons_code: list[str] = []

    blocs_fences = re.findall(r"```[\s\S]*?```", contenu)
    if blocs_fences:
        lignes_code = sum(len(b.splitlines()) - 2 for b in blocs_fences)
        if lignes_code >= 8 or sum(len(b) for b in blocs_fences) >= 280:
            score_code += 4
            raisons_code.append(f"bloc de code ({max(1, lignes_code)} lignes)")
        else:
            score_code += 2

    hits_syntaxe = sum(1 for m in _MOTIFS_CODE[1:] if re.search(m, contenu))
    if hits_syntaxe >= 2:
        score_code += 2
        raisons_code.append("structures de programmation multiples")
    elif hits_syntaxe == 1 and nb_lignes >= 6:
        score_code += 1

    if nb_lignes >= 12 and hits_syntaxe >= 1:
        score_code += 3
        raisons_code.append(f"{nb_lignes} lignes de code")

    notation = _MOTIF_COMPLEXITE_ALGO.search(contenu)
    if notation:
        score_code += 4
        raisons_code.append(f"complexité algorithmique ({notation.group(0).strip()})")

    hits_avance = [k for k in _MOTS_CLES_CODE_AVANCE if k in c_s]
    if hits_avance and (hits_syntaxe >= 1 or blocs_fences or nb_cars >= 180):
        score_code += 2
        raisons_code.append("conception/analyse technique")
    elif len(hits_avance) >= 2:
        score_code += 3
        raisons_code.append("demande d'ingénierie avancée")

    if score_code >= 4:
        return AnalyseComplexite(
            True,
            "code_complexe",
            score_code,
            tuple(raisons_code) or ("code long ou technique",),
        )

    # --- Analyse texte ---
    score_texte = 0
    raisons_texte: list[str] = []

    if nb_cars >= 1400 or nb_mots >= 220:
        score_texte += 4
        raisons_texte.append(f"{nb_mots} mots")
    elif nb_cars >= 750 or nb_mots >= 120:
        score_texte += 2
        raisons_texte.append(f"texte long ({nb_mots} mots)")

    hits_texte = [k for k in _MOTS_CLES_TEXTE_AVANCE if k in c_s]
    if len(hits_texte) >= 2:
        score_texte += 3
        raisons_texte.append("analyse rédactionnelle avancée")
    elif len(hits_texte) == 1:
        score_texte += 2
        raisons_texte.append("registre spécialisé/analytique")

    nb_puces = sum(1 for l in lignes if re.match(r"^\s*(?:[-*•]|\d+[.)])\s+", l))
    nb_questions = contenu.count("?")
    if nb_puces >= 4 or nb_questions >= 3:
        score_texte += 2
        raisons_texte.append("contraintes ou sous-questions multiples")

    if score_texte >= 4:
        return AnalyseComplexite(
            True,
            "texte_complexe",
            score_texte,
            tuple(raisons_texte) or ("texte long ou structuré",),
        )

    return AnalyseComplexite(False, "simple", max(score_code, score_texte), ())


# ---------------------------------------------------------------------------
# 2. Suivi du quota Gemini (minute + jour)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class EtatQuota:
    rpm_utilise: int
    rpm_limite: int
    rpd_utilise: int
    rpd_limite: int
    disponible: bool
    attente_sec: int
    raison_blocage: str

    @property
    def rpm_restant(self) -> int:
        return max(0, self.rpm_limite - self.rpm_utilise)

    @property
    def rpd_restant(self) -> int:
        return max(0, self.rpd_limite - self.rpd_utilise)

    def texte_resume(self) -> str:
        return (
            f"{self.rpm_restant}/{self.rpm_limite} cette minute · "
            f"{self.rpd_restant}/{self.rpd_limite} aujourd'hui"
        )


class QuotaGemini:
    """Gestionnaire persistant et thread-safe des quotas Gemini gratuits."""

    def __init__(
        self,
        chemin: Path | None = None,
        rpm_limite: int = RPM_DEFAUT,
        rpd_limite: int = RPD_DEFAUT,
    ):
        self.chemin = Path(chemin) if chemin else chemin_quota_defaut()
        self.rpm_limite = max(1, int(rpm_limite))
        self.rpd_limite = max(1, int(rpd_limite))
        self._lock = threading.Lock()
        self._minute_ts: list[float] = []
        self._jour: str = self._date_courante()
        self._appels_jour: int = 0
        self._charger()

    @staticmethod
    def _date_courante(now: float | None = None) -> str:
        return securite.jour_pacifique(now if now is not None else time.time())

    def _charger(self) -> None:
        if not self.chemin.exists():
            return
        try:
            data = json.loads(self.chemin.read_text(encoding="utf-8"))
            self._minute_ts = [float(t) for t in data.get("minute_ts", [])]
            self._jour = str(data.get("jour", self._date_courante()))
            self._appels_jour = max(0, int(data.get("appels_jour", 0)))
        except Exception:
            self._minute_ts = []
            self._jour = self._date_courante()
            self._appels_jour = 0

    def _sauver(self) -> None:
        try:
            self.chemin.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "minute_ts": self._minute_ts,
                "jour": self._jour,
                "appels_jour": self._appels_jour,
            }
            self.chemin.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except OSError as exc:
            journal.exception("routeur_gemini_quota", exc)

    def _nettoyer(self, now: float) -> None:
        seuil = now - FENETRE_MINUTE
        self._minute_ts = [t for t in self._minute_ts if t > seuil]
        aujourd_hui = self._date_courante(now)
        if self._jour != aujourd_hui:
            self._jour = aujourd_hui
            self._appels_jour = 0

    def etat(self, now: float | None = None) -> EtatQuota:
        t = time.time() if now is None else float(now)
        with self._lock:
            self._nettoyer(t)
            rpm_u = len(self._minute_ts)
            rpd_u = self._appels_jour
            if rpd_u >= self.rpd_limite:
                return EtatQuota(
                    rpm_u,
                    self.rpm_limite,
                    rpd_u,
                    self.rpd_limite,
                    False,
                    0,
                    f"Quota journalier Gemini atteint ({rpd_u}/{self.rpd_limite}).",
                )
            if rpm_u >= self.rpm_limite:
                plus_ancien = min(self._minute_ts)
                attente = max(1, int(math.ceil(FENETRE_MINUTE - (t - plus_ancien))))
                return EtatQuota(
                    rpm_u,
                    self.rpm_limite,
                    rpd_u,
                    self.rpd_limite,
                    False,
                    attente,
                    f"Limite par minute atteinte ({rpm_u}/{self.rpm_limite}). Réessaie dans {attente} s.",
                )
            return EtatQuota(rpm_u, self.rpm_limite, rpd_u, self.rpd_limite, True, 0, "")

    def reserver_appel(self, now: float | None = None) -> tuple[bool, EtatQuota]:
        """Verifie et consomme 1 unite de quota atomiquement si disponible."""
        t = time.time() if now is None else float(now)
        with self._lock:
            self._nettoyer(t)
            etat_avant = self._etat_sans_verrou(t)
            if not etat_avant.disponible:
                return False, etat_avant
            self._minute_ts.append(t)
            self._appels_jour += 1
            self._sauver()
            return True, self._etat_sans_verrou(t)

    def _etat_sans_verrou(self, t: float) -> EtatQuota:
        rpm_u = len(self._minute_ts)
        rpd_u = self._appels_jour
        if rpd_u >= self.rpd_limite:
            return EtatQuota(
                rpm_u,
                self.rpm_limite,
                rpd_u,
                self.rpd_limite,
                False,
                0,
                f"Quota journalier Gemini atteint ({rpd_u}/{self.rpd_limite}).",
            )
        if rpm_u >= self.rpm_limite:
            plus_ancien = min(self._minute_ts)
            attente = max(1, int(math.ceil(FENETRE_MINUTE - (t - plus_ancien))))
            return EtatQuota(
                rpm_u,
                self.rpm_limite,
                rpd_u,
                self.rpd_limite,
                False,
                attente,
                f"Limite par minute atteinte ({rpm_u}/{self.rpm_limite}). Réessaie dans {attente} s.",
            )
        return EtatQuota(rpm_u, self.rpm_limite, rpd_u, self.rpd_limite, True, 0, "")


import math  # noqa: E402


# ---------------------------------------------------------------------------
# 3. Client API Gemini (REST leger, sans import lourd au demarrage)
# ---------------------------------------------------------------------------
def lire_cle_gemini(cle_reglage: str = "", dossier_env: Path | None = None) -> str:
    """Cherche la cle API Gemini dans l'ordre : argument, env, .env local, reglage."""
    if cle_reglage and cle_reglage.strip():
        return cle_reglage.strip()
    for var in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        val = os.environ.get(var, "").strip()
        if val:
            return val
    from chemins import DOSSIER_APP

    env_path = (dossier_env or DOSSIER_APP) / ".env"
    if env_path.exists():
        try:
            for ligne in env_path.read_text(encoding="utf-8").splitlines():
                ligne = ligne.strip()
                if not ligne or ligne.startswith("#") or "=" not in ligne:
                    continue
                k, v = ligne.split("=", 1)
                if k.strip() in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
                    val = v.strip().strip("\"'")
                    if val:
                        return val
        except OSError as exc:
            journal.exception("routeur_gemini_cle", exc)
    return ""


def tester_disponibilite_gemini(cle_api: str, timeout: float = 4.0) -> tuple[bool, str]:
    """Teste legerement l'acces a l'API Gemini sans consommer de generation."""
    cle = (cle_api or "").strip()
    if not cle:
        return False, "Clé API Gemini manquante (GEMINI_API_KEY)"
    url = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1"
    req = urllib.request.Request(
        url,
        headers={
            "x-goog-api-key": cle,
            "User-Agent": "SigmaBarre/2.0",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if 200 <= resp.status < 300:
                return True, "API Gemini joignable et clé validée"
            return False, f"Réponse inattendue de Gemini (HTTP {resp.status})"
    except urllib.error.HTTPError as err:
        if err.code in (400, 401, 403):
            return False, f"Clé API Gemini invalide ou refusée (HTTP {err.code})"
        if err.code == 429:
            return False, "Quota Gemini temporairement saturé (HTTP 429)"
        return False, f"Erreur HTTP Gemini ({err.code})"
    except Exception as exc:
        return False, f"Gemini inaccessible : {exc}"


def demander_gemini(
    messages: list[dict[str, str]],
    stop: threading.Event,
    cle_api: str,
    modele: str = MODELE_GEMINI_DEFAUT,
    temperature: float = 0.4,
) -> Iterator[str]:
    """Streame une reponse depuis l'API REST Gemini (streamGenerateContent)."""
    cle = (cle_api or "").strip()
    if not cle:
        raise RuntimeError("Clé API Gemini non configurée.")

    systeme_parts: list[str] = []
    contents: list[dict[str, Any]] = []
    for msg in messages:
        role = msg.get("role", "user")
        texte = msg.get("content", "")
        if not texte:
            continue
        if role == "system":
            systeme_parts.append(texte)
        else:
            gemini_role = "model" if role == "assistant" else "user"
            contents.append({"role": gemini_role, "parts": [{"text": texte}]})

    payload: dict[str, Any] = {
        "contents": contents or [{"role": "user", "parts": [{"text": "Bonjour"}]}],
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": 2048,
        },
    }
    if systeme_parts:
        payload["systemInstruction"] = {"parts": [{"text": "\n\n".join(systeme_parts)}]}

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{modele}:streamGenerateContent?alt=sse"
    )
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": cle,
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        for raw_line in resp:
            if stop.is_set():
                return
            ligne = raw_line.decode("utf-8", "replace").strip()
            if not ligne.startswith("data:"):
                continue
            contenu = ligne[5:].strip()
            if not contenu or contenu == "[DONE]":
                continue
            data = json.loads(contenu)
            if "error" in data:
                raise RuntimeError(data["error"].get("message", str(data["error"])))
            for cand in data.get("candidates", []):
                parts = cand.get("content", {}).get("parts", [])
                for part in parts:
                    morceau = part.get("text")
                    if morceau:
                        yield morceau


# ---------------------------------------------------------------------------
# 4. Resolution de cible pour Traduire / Resumer / Corriger
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class CibleTexte:
    texte: str
    source: str  # "selection", "presse_papiers", "champ", "assistant", "utilisateur"
    libelle_source: str


def resoudre_cible_texte(
    action: str,
    selection: str = "",
    presse_papiers: str = "",
    presse_papiers_recent: bool = False,
    texte_champ: str = "",
    historique: list[dict[str, str]] | None = None,
) -> CibleTexte | None:
    """Resout la source du texte selon l'ordre impose :
    1. texte selectionne / presse-papiers recent
    2. texte en cours de saisie dans le champ
    3. dernier message pertinent (assistant pour Resumer/Traduire, user pour Corriger)
    (repli presse-papiers non vide si ni champ ni historique pertinent n'existent)
    """
    action_norm = _sans_accents(action)

    sel = (selection or "").strip()
    if sel:
        return CibleTexte(sel, "selection", "texte sélectionné")

    pp = (presse_papiers or "").strip()
    if pp and presse_papiers_recent:
        return CibleTexte(pp, "presse_papiers", "presse-papiers récent")

    champ = (texte_champ or "").strip()
    if champ:
        return CibleTexte(champ, "champ", "texte saisi")

    role_cible = "user" if "corrig" in action_norm else "assistant"
    if historique:
        for msg in reversed(historique):
            if msg.get("role") == role_cible and (msg.get("content") or "").strip():
                lib = (
                    "dernier message utilisateur"
                    if role_cible == "user"
                    else "dernière réponse de l'assistant"
                )
                return CibleTexte(msg["content"].strip(), role_cible, lib)

    # Dernier filet : presse-papiers non vide meme s'il est plus ancien
    if pp:
        return CibleTexte(pp, "presse_papiers", "presse-papiers")

    return None


def message_cible_absente(action: str) -> str:
    action_norm = _sans_accents(action)
    if "corrig" in action_norm:
        dernier = "ton dernier message envoyé"
    else:
        dernier = "la dernière réponse de l'assistant"
    return (
        f"### Aucun texte ciblé pour « {action} »\n\n"
        "Pour utiliser cette action, fournis un texte d'une de ces façons :\n"
        "- **Sélectionne** un passage dans la réponse ou dans le champ de saisie ;\n"
        "- **Copie** (`Ctrl+C`) un texte récent dans le presse-papiers ;\n"
        "- **Saisis** un texte directement dans la barre ;\n"
        f"- Ou lance d'abord un échange afin d'utiliser **{dernier}**."
    )


def verifier_integrite_quota(chemin: Path | None = None) -> tuple[bool, str]:
    """Verifie le fonctionnement du suivi de quota Gemini."""
    q = QuotaGemini(chemin=chemin)
    st = q.etat()
    if st.rpm_limite <= 0 or st.rpd_limite <= 0:
        return False, "Limites de quota Gemini invalides"
    return True, f"Quota disponible : {st.texte_resume()}"


# ---------------------------------------------------------------------------
# 3. Capacite du modele local : quand passer la main a Gemini automatiquement
# ---------------------------------------------------------------------------
# Mots entiers (apres normalisation) qui montrent une demande trop lourde pour le petit modele.
_MOTIFS_REDACTION = (
    "redige",
    "redaction",
    "dissertation",
    "plan detaille",
    "plan de memoire",
    "etude de cas",
    "cahier des charges",
    "bibliographie",
    "rapport complet",
)
_MOTIFS_RAISONNEMENT = (
    "demontre",
    "demonstration",
    "justifie rigoureusement",
    "argumente",
    "these",
    "compare",
    "comparaison",
    "difference entre",
    "avantages et inconvenients",
    "explique en detail",
)
_MOTIFS_CODE_LOURD = (
    "code",
    "python",
    "javascript",
    "html",
    "algorithme",
    "debug",
    "refactor",
    "refactorise",
    "corrige mon code",
    "optimise ce code",
)
_MOTIFS_HORS_PORTEE = _MOTIFS_REDACTION + _MOTIFS_RAISONNEMENT + _MOTIFS_CODE_LOURD

_MARQUES_FAIBLESSE = (
    "je ne sais pas",
    "je ne peux pas",
    "je ne suis pas capable",
    "je ne comprends pas",
    "en tant que modele",
    "je n ai pas acces",
    "je ne dispose pas",
    "je ne connais pas",
    "desole",
    "impossible de repondre",
    "reponse vide",
    "je ne suis pas sur",
    "je ne peux pas repondre",
    "hors de ma portee",
)


def capacite_locale_insuffisante(question: str) -> tuple[bool, str]:
    """Le petit modele local peut-il raisonnablement repondre ? (heuristique)

    Retourne (True, raison) quand mieux vaut passer directement a Gemini.
    """
    contenu = (question or "").strip()
    if not contenu:
        return False, ""
    q = _sans_accents(contenu.lower())
    # donnees en temps reel : Gemini sans web inventerait, on reste en local/web
    if re.search(
        r"\b(meteo|temps qu.il fait|actualite|news|prix|cours de bourse|score|match|horaire|demain|aujourd.hui|ce soir)\b",
        q,
    ):
        return False, ""
    mots = contenu.split()
    raisons: list[str] = []

    trouves = [m for m in _MOTIFS_HORS_PORTEE if re.search(rf"\b{re.escape(m)}s?\b", q)]
    if trouves:
        raisons.append("demande hors portée du petit modèle (" + ", ".join(trouves[:3]) + ")")

    if len(contenu) >= 220 or len(mots) >= 40:
        raisons.append(f"question longue ({len(mots)} mots)")

    if contenu.count("?") >= 2:
        raisons.append("plusieurs questions à la fois")

    if len(mots) >= 12 and re.search(r"\b(puis|ensuite|enfin|d.abord|etape)\b", q):
        raisons.append("plusieurs étapes demandées")

    return (bool(raisons), " · ".join(raisons))


def reponse_locale_faible(texte: str) -> bool:
    """La reponse locale est-elle vide, evasive ou repetitive (donc a refaire) ?"""
    propre = _sans_accents((texte or "").lower()).strip()
    if len(propre) < 25:
        return True
    if any(marque in propre for marque in _MARQUES_FAIBLESSE):
        return True
    lignes = [ligne.strip() for ligne in propre.splitlines() if ligne.strip()]
    if len(lignes) >= 3 and len(set(lignes)) <= max(1, len(lignes) // 3):
        return True
    if propre.endswith("?") and len(propre) < 140:
        return True
    return False
