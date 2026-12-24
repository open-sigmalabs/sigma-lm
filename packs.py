"""Packs optionnels de Sigma (hors-ligne, confidentialite renforcee, voix).

La base de Sigma reste legere : Sigma.exe, le filtre PII regex (zero Mo) et SymPy.
Colab T4 (Gemma 4 26B) et NVIDIA NIM fonctionnent sans aucun pack. Chaque pack
n'est telecharge que sur demande explicite de l'utilisateur :

- hors_ligne (~850 Mo) : llama-server.exe (llama.cpp) + gemma-3-1b-it Q4_K_M ;
- confidentialite (~107 Mo) : piily-small ONNX dans modele_pii/ ;
- voix (~300 Mo) : Piper (lecture), faster-whisper tiny (dictee) et leur moteur
  Python dans modeles/voix_py/. Telecharge au premier clic sur Lire ou le micro.
"""

from __future__ import annotations
import journal as journal_systeme

import hashlib
import os
import tempfile
import urllib.request
import zipfile
from pathlib import Path

import filtre_pii
import installer_filtre
import installer_voix as _installer_voix
import modeles_locaux
import serveur_local
from chemins import DOSSIER_APP

LLAMA_RELEASE = "b13523"
LLAMA_ASSET = f"llama-{LLAMA_RELEASE}-bin-win-cpu-x64.zip"
LLAMA_URL = f"https://github.com/ggml-org/llama.cpp/releases/download/{LLAMA_RELEASE}/{LLAMA_ASSET}"
LLAMA_SHA256 = "73b79955ad6f384718c9456752e745209f7ddf0fd1600aa29d550a12301aa43e"
LLAMA_TAILLE = 27_719_470
MODELE_SECOURS = "gemma-3-1b-it"

TITRES = {
    "hors_ligne": "Secours local (hors-ligne)",
    "confidentialite": "Pack Confidentialité renforcée",
    "voix": "Pack Voix",
}

# Moteur Python du pack Voix (roues PyPI figees, SHA-256 verifie).
# numpy, onnxruntime et tokenizers sont deja dans Sigma.exe.
ROUES_VOIX = (
    (
        "anyio-4.16.0-py3-none-any.whl",
        "https://files.pythonhosted.org/packages/a9/16/7757fb84c819accc7d7e9af5291b261e4abb8627ee040f99e7d35ef2457a/anyio-4.16.0-py3-none-any.whl",
        "c66ae634e0b8228396b801741beb3294326d4b6102f7bba4041c0dfb58c29026",
    ),
    (
        "av-19.1.0-cp312-abi3-win_amd64.whl",
        "https://files.pythonhosted.org/packages/6b/d0/e684dc38aa450adc3734d3fd757d331728a90cb3e14812199ab874b7ed5d/av-19.1.0-cp312-abi3-win_amd64.whl",
        "08f65c244f6101d295d0562d7fccec842322c6835559054408d5a07a47b85bd7",
    ),
    (
        "click-8.5.1-py3-none-any.whl",
        "https://files.pythonhosted.org/packages/31/7d/164b7ffc8624fe9efb4221bf9af485d5c1e41b9ae118045d2b6dc5457d8b/click-8.5.1-py3-none-any.whl",
        "8bb5376d2006950386f8c6427613334a2acadc5f559cb80e638d00b4df957e37",
    ),
    (
        "colorama-0.4.6-py2.py3-none-any.whl",
        "https://files.pythonhosted.org/packages/d1/d6/3965ed04c63042e047cb6a3e6ed1a63a35087b6a609aa3a15ed8ac56c221/colorama-0.4.6-py2.py3-none-any.whl",
        "4f1d9991f5acc0ca119f9d443620b77f9d6b33703e51011c16baf57afb285fc6",
    ),
    (
        "ctranslate2-4.9.4-cp312-cp312-win_amd64.whl",
        "https://files.pythonhosted.org/packages/d4/2b/f2338098f354b32a9bca0992af32c6746975da2f7246b3bcb01fab3aa4f8/ctranslate2-4.9.4-cp312-cp312-win_amd64.whl",
        "df1bec3e2f3d675e1e3606bbc6be12f69bfb0c060a9c583227758ad2b364f8b0",
    ),
    (
        "faster_whisper-1.2.1-py3-none-any.whl",
        "https://files.pythonhosted.org/packages/05/99/49ee85903dee060d9f08297b4a342e5e0bcfca2f027a07b4ee0a38ab13f9/faster_whisper-1.2.1-py3-none-any.whl",
        "79a66ad50688c0b794dd501dc340a736992a6342f7f95e5811be60b5224a26a7",
    ),
    (
        "filelock-4.7.0-py3-none-any.whl",
        "https://files.pythonhosted.org/packages/98/67/9a25620cfe8714d1cbc824dfa137726f51c3f96907d03481d59dc4b9a826/filelock-4.7.0-py3-none-any.whl",
        "4683ff145006a0a568ae9ebcacedab5b7c36974ff1852beb8d24eb543b68769b",
    ),
    (
        "fsspec-2026.9.0-py3-none-any.whl",
        "https://files.pythonhosted.org/packages/6c/c0/a98505f18594f1bce828bb159cec0fcf9860562f1a2c85913409fc8f3d9e/fsspec-2026.9.0-py3-none-any.whl",
        "8dd6e646e99ea382bd85f97a45e6b526a442d79423a7dc673f1e2756d05fcb5f",
    ),
    (
        "h11-0.16.0-py3-none-any.whl",
        "https://files.pythonhosted.org/packages/04/4b/29cac41a4d98d144bf5f6d33995617b185d14b22401f75ca86f384e87ff1/h11-0.16.0-py3-none-any.whl",
        "63cf8bbe7522de3bf65932fda1d9c2772064ffb3dae62d55932da54b31cb6c86",
    ),
    (
        "hf_xet-1.8.2-cp38-abi3-win_amd64.whl",
        "https://files.pythonhosted.org/packages/1c/6a/4339ce338aac94277456b0e9fd6dde4c5673fce39980c23c62847777b704/hf_xet-1.8.2-cp38-abi3-win_amd64.whl",
        "314b8ad7f03acfa754cbe42f4e3776da9b5f5e53ee833a5de529ed098cceaaa2",
    ),
    (
        "httpcore2-2.18.1-py3-none-any.whl",
        "https://files.pythonhosted.org/packages/3a/99/f09b0debe5548a1c72bda118309d664b281d463670d7afc54094e21784ab/httpcore2-2.18.1-py3-none-any.whl",
        "7efa2a2bb6ee1c499859276252e65083b7ac434f9781a96c9a6d7178b9eec252",
    ),
    (
        "httpx2-2.18.1-py3-none-any.whl",
        "https://files.pythonhosted.org/packages/ec/bc/be583006efe6a5bd50d64d3bbbea90d2bd42a5541868eda4d13359e17d18/httpx2-2.18.1-py3-none-any.whl",
        "72412b3d2491b60287ed0d261b197e3b1b884212a2054925cc486a8f3d878372",
    ),
    (
        "huggingface_hub-2.8.0-py3-none-any.whl",
        "https://files.pythonhosted.org/packages/3f/46/7eaf352186f0255785a32016ea418f1f8a835b660a91c2cf14af70474ed5/huggingface_hub-2.8.0-py3-none-any.whl",
        "e70940e7dda7b2c49d5bfe521d380501322ba9b96c33745318ffd902793c5ad6",
    ),
    (
        "idna-3.22-py3-none-any.whl",
        "https://files.pythonhosted.org/packages/30/a7/caf58945e4b58d65a2e1600a58874c054186ed409c4ea39de423a0862dcb/idna-3.22-py3-none-any.whl",
        "31a31af1332d71003834bba75d6ace36b5c68932a27e803d745d3fb0e78988e4",
    ),
    (
        "packaging-26.4-py3-none-any.whl",
        "https://files.pythonhosted.org/packages/ba/7b/5504f91c9c2733f693d7759e50ede5d27119d4da7e5836c46d3b5ff81d56/packaging-26.4-py3-none-any.whl",
        "81383611a09c1bc0b08b76e0fd5829d7c6824c65b27a6aee339da133f4233ea2",
    ),
    (
        "pathvalidate-3.3.1-py3-none-any.whl",
        "https://files.pythonhosted.org/packages/9a/70/875f4a23bfc4731703a5835487d0d2fb999031bd415e7d17c0ae615c18b7/pathvalidate-3.3.1-py3-none-any.whl",
        "5263baab691f8e1af96092fa5137ee17df5bdfbd6cff1fcac4d6ef4bc2e1735f",
    ),
    (
        "piper_tts-1.9.2-cp39-abi3-win_amd64.whl",
        "https://files.pythonhosted.org/packages/2e/22/61932d4cc8cd39fe970a7ede457e32babee43bbc2b0ace51e235456ddb57/piper_tts-1.9.2-cp39-abi3-win_amd64.whl",
        "0c89e953a9a8dd43fbac1137774607a6d8dc41364575c8ac743e17f5b1ff526c",
    ),
    (
        "pyyaml-6.0.5-cp312-cp312-win_amd64.whl",
        "https://files.pythonhosted.org/packages/53/e8/1f393fa258c0f26d284e8d511b928106754871d2b62a1bb3365aaf220540/pyyaml-6.0.5-cp312-cp312-win_amd64.whl",
        "f570b8a68c24563f835c398a63114daabc93edac6d96500018bf944ebe6b3e17",
    ),
    (
        "tqdm-4.70.2-py3-none-any.whl",
        "https://files.pythonhosted.org/packages/62/3b/1be88874b4a3ba59026e1eb28bf3a1e9b56641162e86cbfd38baeb3282d9/tqdm-4.70.2-py3-none-any.whl",
        "5420da0446299e28e4ffacbf567e78f76c304202c830ce2d8333284137ec592e",
    ),
    (
        "truststore-0.10.5-py3-none-any.whl",
        "https://files.pythonhosted.org/packages/51/e9/3a7820be2bb0fe53b6bc9c3be26d3d1158004e4c3ab953aa6840b955b1e9/truststore-0.10.5-py3-none-any.whl",
        "9aaaedaefaf06d8b206278cf8b5012bc897f485a874503501e12d776df78951c",
    ),
    (
        "typing_extensions-4.16.0-py3-none-any.whl",
        "https://files.pythonhosted.org/packages/49/d3/b8441a820a491ddfc024b0b0cf0393375b75ea13866d9c66727e54c2fc80/typing_extensions-4.16.0-py3-none-any.whl",
        "481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8",
    ),
)
TAILLE_ROUES_VOIX = sum(
    # tailles exactes des roues (octets)
    taille
    for taille in (
        134521,
        30079904,
        126163,
        25335,
        23574107,
        1118909,
        250968,
        221738,
        37515,
        4147924,
        87299,
        99428,
        874943,
        70668,
        140049,
        24305,
        34802488,
        154977,
        80326,
        19017,
        45571,
    )
)


def _dossier(dossier=None) -> Path:
    return Path(dossier) if dossier else DOSSIER_APP


def _partiel(destination: Path) -> Path:
    return destination.with_name(destination.name + ".part")


def _telecharger(
    url: str, destination: Path, sha256: str = "", progres=None, arret=None, timeout: float = 120
) -> Path:
    """Telecharge un fichier (reprise non requise), verifie le SHA-256 s'il est fourni."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    partiel = _partiel(destination)
    empreinte = hashlib.sha256()
    recu = 0
    requete = urllib.request.Request(url, headers={"User-Agent": "Sigma-Packs/1.0"})
    try:
        with (
            urllib.request.urlopen(requete, timeout=timeout) as reponse,
            partiel.open("wb") as sortie,
        ):
            total = int(reponse.headers.get("Content-Length") or 0)
            while True:
                if arret is not None and arret.is_set():
                    raise InterruptedError("Téléchargement annulé.")
                bloc = reponse.read(512 * 1024)
                if not bloc:
                    break
                sortie.write(bloc)
                empreinte.update(bloc)
                recu += len(bloc)
                if progres is not None:
                    progres(recu, total or recu)
    except BaseException:
        try:
            partiel.unlink()
        except OSError as exc:
            journal_systeme.exception("packs_nettoyage_arret", exc)
        raise
    if sha256 and empreinte.hexdigest().lower() != sha256.lower():
        try:
            partiel.unlink()
        except OSError as exc:
            journal_systeme.exception("packs_nettoyage_sha", exc)
        raise ValueError("Le fichier téléchargé est incorrect (SHA-256). Réessaie.")
    os.replace(partiel, destination)
    return destination


def _extraire_zip(archive: Path, destination: Path) -> None:
    """Extrait une archive en refusant les chemins qui sortent du dossier cible."""
    destination = destination.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        for membre in z.infolist():
            cible = (destination / membre.filename).resolve()
            if cible != destination and destination not in cible.parents:
                raise ValueError("Archive refusée : chemin dangereux.")
        z.extractall(destination)


# ------------------------------------------------------------------ hors-ligne
def hors_ligne_installe(dossier=None) -> bool:
    base = _dossier(dossier)
    return serveur_local.installe(base / "llama", base / "modeles")


def installer_hors_ligne(
    dossier=None, progres=None, arret=None, journal=print, modele_cle: str = MODELE_SECOURS
) -> bool:
    """Installe llama.cpp et un modele GGUF choisi (defaut : gemma-3-1b-it)."""
    base = _dossier(dossier)
    modele = modeles_locaux.par_cle(modele_cle)
    if modele is None:
        raise ValueError("Modèle local inconnu.")
    llama_dir = base / "llama"
    dossier_modeles = base / "modeles"
    exe = llama_dir / "llama-server.exe"
    destination_modele = dossier_modeles / modele.fichier

    besoin_llama = not exe.is_file()
    besoin_modele = not destination_modele.is_file()
    total = (LLAMA_TAILLE if besoin_llama else 0) + (800_000_000 if besoin_modele else 0)
    if total <= 0:
        total = 1
    recu_base = 0

    if besoin_llama:
        journal("Téléchargement de llama.cpp (llama-server.exe)…")
        llama_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / LLAMA_ASSET

            def progres_llama(recu, total_llama):
                if progres is not None:
                    progres(recu, max(total, total_llama))

            _telecharger(LLAMA_URL, archive, LLAMA_SHA256, progres_llama, arret)
            _extraire_zip(archive, llama_dir)
        if not exe.is_file():
            raise ValueError("llama-server.exe est absent de l'archive téléchargée.")
        recu_base += LLAMA_TAILLE
        journal("llama.cpp installé.")

    if besoin_modele:
        journal(f"Téléchargement du modèle {modele.nom} ({modele.taille})…")
        dossier_modeles.mkdir(parents=True, exist_ok=True)

        def progres_modele(recu, total_modele):
            if progres is not None:
                progres(recu_base + recu, max(total, recu_base + total_modele, 1))

        modele_ok = modeles_locaux.Modele(
            modele.cle,
            modele.nom,
            modele.fichier,
            modele.taille,
            modele.url,
            modele.sha256,
            modele.note,
        )
        modeles_locaux.telecharger(modele_ok, dossier_modeles, progres=progres_modele, arret=arret)
        try:
            modeles_locaux.ecrire_choix(modele.fichier, dossier_modeles)
        except OSError as exc:
            journal_systeme.exception("packs_choix_modele", exc)
        journal(f"Modèle {modele.nom} installé.")
    else:
        try:
            modeles_locaux.ecrire_choix(modele.fichier, dossier_modeles)
        except OSError as exc:
            journal_systeme.exception("packs_choix_modele_secours", exc)
    if progres is not None:
        final = max(total, recu_base)
        progres(final, final)
    return hors_ligne_installe(base)


# ------------------------------------------------------------ confidentialite
def confidentialite_installe(dossier=None) -> bool:
    return filtre_pii.modele_present(_dossier(dossier) / "modele_pii")


def installer_confidentialite(dossier=None, progres=None, arret=None, journal=print) -> bool:
    base = _dossier(dossier)
    journal("Téléchargement du pack Confidentialité renforcée (piily-small ONNX)…")
    ok = installer_filtre.installer(
        base / "modele_pii", journal=journal, progres=progres, arret=arret
    )
    return bool(ok) and confidentialite_installe(base)


# ----------------------------------------------------------------------- voix
def voix_installe(dossier=None) -> bool:
    import voix

    base = _dossier(dossier)
    if dossier is not None:
        # verification sur un dossier de test
        modele = base / "modeles"
        return (
            (modele / "piper" / f"{voix.NOM_VOIX_PIPER}.onnx").is_file()
            and (modele / "piper" / f"{voix.NOM_VOIX_PIPER}.onnx.json").is_file()
            and (modele / "whisper-tiny" / "model.bin").is_file()
            and (modele / "voix_py" / "faster_whisper" / "__init__.py").is_file()
            and (modele / "voix_py" / "piper_tts" / "__init__.py").is_file()
        )
    voix.preparer_runtime_voix_py()
    return voix.pack_voix_pret()


def installer_voix(dossier=None, progres=None, arret=None, journal=print) -> bool:
    base = _dossier(dossier)
    dossier_modeles = base / "modeles"
    dossier_py = dossier_modeles / "voix_py"
    total = TAILLE_ROUES_VOIX + _installer_voix.TAILLE_FICHIERS_VOIX
    recu_base = 0
    dossier_py.mkdir(parents=True, exist_ok=True)
    for nom, url, sha in ROUES_VOIX:
        marqueur = dossier_py / (nom + ".ok")
        if marqueur.is_file():
            recu_base += _taille_roue(nom)
            if progres is not None:
                progres(recu_base, total)
            continue
        journal(f"Téléchargement du moteur Voix : {nom}…")
        with tempfile.TemporaryDirectory() as tmp:
            roue = Path(tmp) / nom
            taille = _taille_roue(nom)
            offset = recu_base

            def progres_roue(recu, _total, offset=offset):
                if progres is not None:
                    progres(min(total, offset + recu), total)

            _telecharger(url, roue, sha, progres_roue, arret)
            _extraire_zip(roue, dossier_py)
        marqueur.write_text("ok\n", encoding="ascii")
        recu_base += taille
    journal("Téléchargement du modèle vocal Whisper tiny…")
    whisper_dir = dossier_modeles / "whisper-tiny"
    piper_dir = dossier_modeles / "piper"
    taille_whisper = sum(v[0] for v in _installer_voix.FICHIERS_WHISPER.values())
    ok_whisper = _installer_voix.installer(
        whisper_dir,
        journal=journal,
        arret=arret,
        progres=(lambda r, t: progres(min(total, recu_base + r), total)) if progres else None,
    )
    offset_piper = recu_base + taille_whisper
    ok_piper = _installer_voix.installer_piper(
        piper_dir,
        journal=journal,
        arret=arret,
        progres=(lambda r, t: progres(min(total, offset_piper + r), total)) if progres else None,
    )
    if progres is not None:
        progres(total, total)
    if not (ok_whisper and ok_piper):
        return False
    if dossier is not None:
        return voix_installe(base)
    import voix

    voix.preparer_runtime_voix_py()
    return voix.pack_voix_pret()


_TAILLES_ROUES = {
    "anyio-4.16.0-py3-none-any.whl": 134521,
    "av-19.1.0-cp312-abi3-win_amd64.whl": 30079904,
    "click-8.5.1-py3-none-any.whl": 126163,
    "colorama-0.4.6-py2.py3-none-any.whl": 25335,
    "ctranslate2-4.9.4-cp312-cp312-win_amd64.whl": 23574107,
    "faster_whisper-1.2.1-py3-none-any.whl": 1118909,
    "filelock-4.7.0-py3-none-any.whl": 250968,
    "fsspec-2026.9.0-py3-none-any.whl": 221738,
    "h11-0.16.0-py3-none-any.whl": 37515,
    "hf_xet-1.8.2-cp38-abi3-win_amd64.whl": 4147924,
    "httpcore2-2.18.1-py3-none-any.whl": 87299,
    "httpx2-2.18.1-py3-none-any.whl": 99428,
    "huggingface_hub-2.8.0-py3-none-any.whl": 874943,
    "idna-3.22-py3-none-any.whl": 70668,
    "packaging-26.4-py3-none-any.whl": 140049,
    "pathvalidate-3.3.1-py3-none-any.whl": 24305,
    "piper_tts-1.9.2-cp39-abi3-win_amd64.whl": 34802488,
    "pyyaml-6.0.5-cp312-cp312-win_amd64.whl": 154977,
    "tqdm-4.70.2-py3-none-any.whl": 80326,
    "truststore-0.10.5-py3-none-any.whl": 19017,
    "typing_extensions-4.16.0-py3-none-any.whl": 45571,
}


def _taille_roue(nom: str) -> int:
    return _TAILLES_ROUES.get(nom, 0)


# ------------------------------------------------------------------ interface
def est_installe(nom: str, dossier=None) -> bool:
    if nom == "hors_ligne":
        return hors_ligne_installe(dossier)
    if nom == "confidentialite":
        return confidentialite_installe(dossier)
    if nom == "voix":
        return voix_installe(dossier)
    raise ValueError("Pack inconnu.")


def installer(
    nom: str,
    progres=None,
    arret=None,
    journal=print,
    modele_cle: str = MODELE_SECOURS,
    dossier=None,
) -> bool:
    if nom == "hors_ligne":
        return installer_hors_ligne(
            dossier=dossier, progres=progres, arret=arret, journal=journal, modele_cle=modele_cle
        )
    if nom == "confidentialite":
        return installer_confidentialite(
            dossier=dossier, progres=progres, arret=arret, journal=journal
        )
    if nom == "voix":
        return installer_voix(dossier=dossier, progres=progres, arret=arret, journal=journal)
    raise ValueError("Pack inconnu.")
