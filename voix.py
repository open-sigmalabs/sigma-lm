"""Voix locale de Sigma (0.0.5) : dictee en temps reel et lecture a voix haute.

Tout reste sur la machine :
- la dictee capte le micro avec QAudioSource (mono, 16 kHz), garde l'audio EN MEMOIRE
  seulement (jamais de fichier), et le transcrit avec un modele de parole local
  (faster-whisper, dossier `modeles/whisper-tiny`) ;
- la lecture utilise la voix clonee locale (MOSS-TTS-Nano ONNX, reference audio
  dans `modeles/voix_clonee/reference_moss.wav` et moteur dans
  `modeles/voix_clonee/moss/`), sinon la voix neuronale Piper (`modeles/piper/`),
  sinon la voix Windows (SAPI).
Aucune donnee ne part sur le reseau, meme si le mode en ligne est actif.

Le module s'importe sans QtMultimedia ni faster-whisper : s'il manque quelque chose,
`disponibilite()` le dit et l'interface grise le bouton, sans jamais planter.
"""

from __future__ import annotations
import journal

import importlib.util
import io
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import wave
from array import array

from PySide6.QtCore import QObject, QTimer, Signal

from chemins import DOSSIER_APP

FREQUENCE = 16000  # Hz, mono, 16 bits
OCTETS_PAR_SECONDE = FREQUENCE * 2
PAS = 1.0  # une transcription par seconde d'audio recu
MAX_SEGMENT = 10.0  # au-dela, le texte du segment est « confirme » et l'audio repart a zero
SILENCE_RMS = 5  # en dessous : silence (int16)
SILENCE_DUREE = 0.8  # secondes de silence qui confirment un segment
NOM_MODELE = "tiny"
DOSSIER_MODELE = DOSSIER_APP / "modeles" / "whisper-tiny"
DOSSIER_PIPER = DOSSIER_APP / "modeles" / "piper"
NOM_VOIX_PIPER = "fr_FR-siwis-medium"
FICHIER_PIPER = DOSSIER_PIPER / f"{NOM_VOIX_PIPER}.onnx"
DOSSIER_CLONE = DOSSIER_APP / "modeles" / "voix_clonee"
REFERENCE_CLONE = DOSSIER_CLONE / "reference_moss.wav"
DOSSIER_MOSS = DOSSIER_CLONE / "moss"
DOSSIER_PY_CLONE = DOSSIER_MOSS / "py"
DOSSIER_MOSS_LM = DOSSIER_MOSS / "MOSS-TTS-Nano-100M-ONNX"
DOSSIER_MOSS_CODEC = DOSSIER_MOSS / "MOSS-Audio-Tokenizer-Nano-ONNX"
DOSSIER_VOIX_PY = DOSSIER_APP / "modeles" / "voix_py"
_runtime_voix_prepare = False


def preparer_runtime_voix_py() -> None:
    """Rend le moteur du pack Voix importable (roues extraites dans modeles/voix_py)."""
    global _runtime_voix_prepare
    if not DOSSIER_VOIX_PY.is_dir() or _runtime_voix_prepare:
        return
    _runtime_voix_prepare = True
    chemin = str(DOSSIER_VOIX_PY)
    if chemin not in sys.path:
        sys.path.insert(0, chemin)
    if hasattr(os, "add_dll_directory"):
        for dossier in [DOSSIER_VOIX_PY, *DOSSIER_VOIX_PY.rglob("*")]:
            if not dossier.is_dir():
                continue
            try:
                if any(p.suffix.lower() in (".pyd", ".dll") for p in dossier.iterdir()):
                    os.add_dll_directory(str(dossier))
            except Exception as exc:
                journal.exception("voix_dll", exc)
    try:
        importlib.invalidate_caches()
    except Exception as exc:
        journal.exception("voix_cache", exc)


def _whisper_present() -> bool:
    return (DOSSIER_MODELE / "model.bin").is_file() and (DOSSIER_MODELE / "config.json").is_file()


def pack_voix_pret() -> bool:
    """Vrai si le pack Voix (Piper + faster-whisper + modeles) est complet."""
    preparer_runtime_voix_py()
    return bool(
        _piper_pret()
        and _whisper_present()
        and importlib.util.find_spec("faster_whisper") is not None
    )


# ------------------------------------------------------------ disponibilite
def _audio_present() -> bool:
    """Un module de capture audio est-il disponible (sounddevice, sinon QtMultimedia) ?"""
    for nom in ("sounddevice", "PySide6.QtMultimedia"):
        try:
            if importlib.util.find_spec(nom) is not None:
                return True
        except Exception as exc:
            journal.exception("voix_capture_disponible", exc)
    try:
        from PySide6 import QtMultimedia  # noqa: F401

        return True
    except Exception:
        return False


def disponibilite() -> tuple[bool, str]:
    """La dictee locale peut-elle demarrer ? (module audio, pack Voix telecharge)."""
    preparer_runtime_voix_py()
    if not _audio_present():
        return False, ("La dictée a besoin du module audio de PySide6 (QtMultimedia), absent ici.")
    if importlib.util.find_spec("faster_whisper") is None or not _whisper_present():
        return False, (
            "La dictée a besoin du pack Voix (~300 Mo). Il se télécharge "
            "automatiquement au premier clic sur le micro."
        )
    return True, ""


def _piper_pret() -> bool:
    """Voix neuronale locale installee (module piper_tts + modele fr_FR-siwis-medium) ?"""
    preparer_runtime_voix_py()
    if importlib.util.find_spec("piper_tts") is None:
        return False
    return FICHIER_PIPER.is_file() and FICHIER_PIPER.with_suffix(".onnx.json").is_file()


def _preparer_clone() -> None:
    """Rend le moteur MOSS (installe dans `modeles/voix_clonee/moss/py`) importable."""
    if not DOSSIER_PY_CLONE.is_dir():
        return
    chemin = str(DOSSIER_PY_CLONE)
    if chemin in sys.path:
        sys.path.remove(chemin)
    sys.path.insert(0, chemin)
    if hasattr(os, "add_dll_directory"):
        for dossier in (
            DOSSIER_PY_CLONE,
            DOSSIER_PY_CLONE / "sentencepiece.libs",
            DOSSIER_PY_CLONE / "_soundfile_data",
        ):
            if dossier.is_dir():
                try:
                    os.add_dll_directory(str(dossier))
                except Exception as exc:
                    journal.exception("voix_dll_clone", exc)


def _voix_clonee_pret() -> bool:
    """Voix clonee prete : reference audio, modeles MOSS et moteur importable ?"""
    if not REFERENCE_CLONE.is_file():
        return False
    if not (DOSSIER_MOSS_LM / "moss_tts_prefill.onnx").is_file():
        return False
    if not (DOSSIER_MOSS_CODEC / "moss_audio_tokenizer_decode_full.onnx").is_file():
        return False
    try:
        _preparer_clone()
        return importlib.util.find_spec("onnx_tts_runtime") is not None
    except Exception:
        return False


def lecture_disponible() -> tuple[bool, str]:
    """La lecture a voix haute est locale (Piper, ou voix Windows SAPI en repli)."""
    if sys.platform != "win32":
        return False, "La lecture à voix haute utilise la voix Windows : indisponible ici."
    return True, ""


# ------------------------------------------------------------ audio
def _rms(donnees: bytes) -> float:
    """Niveau efficace (int16) d'un morceau d'audio : 0 pour du silence."""
    if len(donnees) < 2:
        return 0.0
    echantillons = array("h")
    echantillons.frombytes(donnees[: len(donnees) // 2 * 2])
    if sys.byteorder == "big":
        echantillons.byteswap()
    if not echantillons:
        return 0.0
    return (sum(v * v for v in echantillons) / len(echantillons)) ** 0.5


_transcripteur = None


def transcrire(donnees: bytes, langue: str = "fr") -> str:
    """Transcrit un morceau d'audio (PCM 16 kHz mono 16 bits) avec le modele local."""
    global _transcripteur
    if not donnees:
        return ""
    preparer_runtime_voix_py()
    try:
        import numpy as np
        from faster_whisper import WhisperModel
    except Exception as exc:
        raise RuntimeError(
            "La dictée a besoin du pack Voix (~300 Mo). Il se télécharge "
            "automatiquement au premier clic sur le micro."
        ) from exc
    if _transcripteur is None:
        if not _whisper_present():
            raise RuntimeError(
                "Le modèle vocal est absent : télécharge le pack Voix "
                "(premier clic sur le micro ou Lire)."
            )
        _transcripteur = WhisperModel(str(DOSSIER_MODELE), device="cpu", compute_type="int8")
    flottants = np.frombuffer(donnees[: len(donnees) // 2 * 2], dtype="<i2").astype("float32")
    flottants = flottants / 32768.0
    niveau = _rms(donnees)
    if niveau > 8:  # micro faible : on remonte le signal avant Whisper
        flottants = flottants * min(40.0, 3000.0 / niveau)
    segments, _info = _transcripteur.transcribe(
        flottants, language=(langue or "fr"), beam_size=1, vad_filter=False
    )
    return " ".join(s.text.strip() for s in segments).strip()


class _FluxSon:
    """Flux PCM 16 kHz mono rempli par le callback sounddevice (thread PortAudio)."""

    def __init__(self):
        self._tampon = bytearray()
        self._verrou = threading.Lock()
        self._flux = None

    def demarrer(self):
        import sounddevice as sd

        def rappel(indata, frames, temps, statut):
            with self._verrou:
                self._tampon.extend(indata.tobytes())

        self._flux = sd.InputStream(
            samplerate=FREQUENCE,
            channels=1,
            dtype="int16",
            blocksize=int(FREQUENCE * 0.05),
            callback=rappel,
        )
        self._flux.start()
        return self

    def readAll(self):
        with self._verrou:
            donnees = bytes(self._tampon)
            self._tampon.clear()
        return donnees

    def arreter(self):
        flux, self._flux = self._flux, None
        if flux is not None:
            try:
                flux.stop()
                flux.close()
            except Exception as exc:
                journal.exception("voix_flux", exc)


class _SourceSon:
    """Micro reel par sounddevice (WASAPI) : fiable quand QtMultimedia ne recoit rien."""

    def __init__(self, parent=None):
        self._flux = None

    def demarrer(self):
        flux = _FluxSon()
        try:
            flux.demarrer()
        except Exception as exc:
            raise OSError(f"Le micro n'a pas démarré : {exc}") from exc
        self._flux = flux
        return flux

    def arreter(self):
        flux, self._flux = self._flux, None
        if flux is not None:
            flux.arreter()


def _choisir_source(parent=None):
    """sounddevice d'abord (capture WASAPI fiable), sinon QtMultimedia."""
    try:
        if importlib.util.find_spec("sounddevice") is not None:
            return _SourceSon(parent)
    except Exception as exc:
        journal.exception("voix_source", exc)
    return _SourceQt(parent)


class _SourceQt:
    """Micro reel (QtMultimedia) : QAudioSource en 16 kHz mono, 16 bits signes."""

    def __init__(self, parent=None):
        self._parent = parent
        self._source = None

    def demarrer(self):
        from PySide6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices

        appareil = QMediaDevices.defaultAudioInput()
        if appareil is None or appareil.isNull():
            raise OSError("Aucun micro n'est branché ou autorisé.")
        format_audio = QAudioFormat()
        format_audio.setSampleRate(FREQUENCE)
        format_audio.setChannelCount(1)
        format_audio.setSampleFormat(QAudioFormat.Int16)
        if not appareil.isFormatSupported(format_audio):
            raise OSError("Le micro ne gère pas le format 16 kHz mono.")
        self._source = QAudioSource(appareil, format_audio, self._parent)
        flux = self._source.start()
        if flux is None:
            raise OSError("Le micro n'a pas démarré (autorisation refusée ?).")
        return flux

    def arreter(self):
        if self._source is not None:
            self._source.stop()


# ------------------------------------------------------------ dictee
class Dictee(QObject):
    """Dictee locale : capte le micro, transcrit par morceaux d'une seconde.

    Signaux :
    - `provisoire(texte)` : texte en cours (confirme + segment courant) ;
    - `confirme(texte)` : texte du segment fige (apres un silence ou 10 s) ;
    - `erreur(message)` : probleme lisible (micro, modele...).
    """

    provisoire = Signal(str)
    confirme = Signal(str)
    erreur = Signal(str)
    etat = Signal(bool)

    def __init__(self, parent=None, source=None, transcribe=None, langue="fr"):
        super().__init__(parent)
        self._parent = parent
        self._source = source  # fourni par les tests (faux micro)
        self._transcribe = transcribe or transcrire
        self._langue = langue or "fr"
        self._ecoute = False
        self._appareil = None
        self._segment = bytearray()
        self._confirme = ""
        self._dernier = ""
        self.en_pause = False
        self.volume = 0.0  # niveau du dernier morceau (anime l'ecran d'ecoute)
        self._timer = QTimer(self, interval=100, timeout=self._lire)

    @property
    def ecoute(self) -> bool:
        return self._ecoute

    def definir_langue(self, langue: str) -> None:
        if langue:
            self._langue = langue

    def disponible(self) -> tuple[bool, str]:
        """Pret a demarrer ? Une source fournie (tests, autre materiel) dispense du controle."""
        if self._source is not None:
            return True, ""
        return disponibilite()

    def demarrer(self) -> bool:
        if self._ecoute:
            return True
        ok, message = self.disponible()
        if not ok:
            self.erreur.emit(message)
            return False
        if self._source is None:
            self._source = _choisir_source(self._parent)
        try:
            self._appareil = self._source.demarrer()
            if self._appareil is None:
                raise OSError("Le micro n'a pas démarré (autorisation refusée ?).")
        except Exception as exc:  # jamais de plantage : un message clair
            self._couper_source()
            self._appareil = None
            self.erreur.emit(str(exc))
            return False
        self._segment = bytearray()
        self._confirme = ""
        self._dernier = ""
        self._ecoute = True
        self.en_pause = False
        self.volume = 0.0
        self._timer.start()
        self.etat.emit(True)
        return True

    def arreter(self) -> None:
        if not self._ecoute:
            return
        self._timer.stop()
        self._ecoute = False
        self._appareil = None
        if not self.en_pause:  # en pause, le micro est deja coupe
            self._couper_source()
        self.en_pause = False
        self._vider_segment()
        self.etat.emit(False)

    def _vider_segment(self) -> None:
        """Transcrit le dernier morceau pour ne rien perdre."""
        segment, self._segment = self._segment, bytearray()
        dernier, self._dernier = self._dernier, ""
        self.volume = 0.0
        if segment:
            texte = self._transcrire(segment) or dernier
            if texte:
                self._confirmer(texte)

    def mettre_en_pause(self) -> None:
        """Coupe vraiment le micro, sans perdre le texte deja dicte."""
        if not self._ecoute or self.en_pause:
            return
        self._timer.stop()
        self._appareil = None
        self._couper_source()
        self.en_pause = True
        self._vider_segment()

    def reprendre(self) -> bool:
        if not self._ecoute or not self.en_pause:
            return False
        try:
            self._appareil = self._source.demarrer()
            if self._appareil is None:
                raise OSError("Le micro n'a pas démarré (autorisation refusée ?).")
        except Exception as exc:
            self.erreur.emit(str(exc))
            return False
        self.en_pause = False
        self._timer.start()
        return True

    def _couper_source(self) -> None:
        try:
            if self._source is not None:
                self._source.arreter()
        except Exception as exc:
            journal.exception("voix_coupe", exc)

    def _lire(self) -> None:
        if not self._ecoute or self._appareil is None:
            return
        try:
            donnees = bytes(self._appareil.readAll())
        except Exception:
            return
        if donnees:
            self.traiter(donnees)

    # --- traitement (appele par le timer, ou directement en test)
    def traiter(self, donnees: bytes) -> None:
        """Ajoute de l'audio (PCM 16 kHz mono). Une transcription par seconde d'audio."""
        if not donnees or self.en_pause:
            return
        self.volume = _rms(donnees)
        self._segment.extend(donnees)
        if len(self._segment) < int(PAS * OCTETS_PAR_SECONDE):
            return
        texte = self._transcrire(self._segment)
        if texte:
            self._dernier = texte
        provisoire = (self._confirme + " " + (texte or self._dernier)).strip()
        if provisoire:
            self.provisoire.emit(provisoire)
        fin_audio = self._segment[-int(SILENCE_DUREE * OCTETS_PAR_SECONDE) :]
        duree = len(self._segment) / OCTETS_PAR_SECONDE
        if _rms(fin_audio) < SILENCE_RMS or duree >= MAX_SEGMENT:
            suite = texte or self._dernier
            self._segment = bytearray()
            self._dernier = ""
            if suite:
                self._confirmer(suite)

    def _transcrire(self, donnees) -> str:
        try:
            return str(self._transcribe(bytes(donnees), self._langue) or "").strip()
        except Exception as exc:
            self.erreur.emit(str(exc))
            return ""

    def _confirmer(self, texte: str) -> None:
        ancre = self._confirme
        if ancre and texte.startswith(ancre):
            self._confirme = texte
        else:
            self._confirme = (self._confirme + " " + texte).strip()
        self.provisoire.emit(self._confirme)
        self.confirme.emit(self._confirme)


# ------------------------------------------------------------ lecture (Piper, repli SAPI)
_processus_lecture = None
_voix_piper = None
_voix_moss = None
_fil_lecture = None
_arret_lecture = None
_fin_lecture = 0.0


def _charger_piper():
    global _voix_piper
    if _voix_piper is None and _piper_pret():
        from piper_tts import PiperVoice

        _voix_piper = PiperVoice.load(str(FICHIER_PIPER))
    return _voix_piper


def _charger_moss():
    """Charge le moteur MOSS-TTS-Nano (voix clonee) une seule fois, en local."""
    global _voix_moss
    if _voix_moss is None and _voix_clonee_pret():
        _preparer_clone()
        from onnx_tts_runtime import OnnxTtsRuntime

        _voix_moss = OnnxTtsRuntime(model_dir=str(DOSSIER_MOSS), thread_count=4)
    return _voix_moss


def _texte_lisible(texte: str) -> str:
    """Retire le balisage Markdown pour une lecture naturelle."""
    t = re.sub(r"```.*?```", " ", str(texte or ""), flags=re.S)
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"[*_`#>]+", "", t)
    return re.sub(r"\s+", " ", t).strip()


def _lire_piper(texte: str, arret: threading.Event) -> None:
    """Synthese neuronale locale puis lecture en memoire (aucun fichier)."""
    global _fin_lecture
    try:
        import winsound

        voix_piper = _charger_piper()
        if voix_piper is None:
            return
        morceaux = list(voix_piper.synthesize(texte))
        if arret.is_set() or not morceaux:
            return
        premier = morceaux[0]
        tampon = io.BytesIO()
        with wave.open(tampon, "wb") as w:
            w.setnchannels(premier.sample_channels)
            w.setsampwidth(premier.sample_width)
            w.setframerate(premier.sample_rate)
            octets = 0
            for morceau in morceaux:
                donnees = morceau.audio_int16_bytes
                w.writeframes(donnees)
                octets += len(donnees)
        if arret.is_set():
            return
        duree = octets / max(
            1, premier.sample_rate * premier.sample_width * premier.sample_channels
        )
        if not arret.is_set():
            _fin_lecture = time.monotonic() + duree
            winsound.PlaySound(tampon.getvalue(), winsound.SND_MEMORY)
            _fin_lecture = 0.0
    except Exception:
        _fin_lecture = 0.0


def _decouper_texte(texte: str, taille: int = 280) -> list[str]:
    """Decoupe un texte long en phrases (chaque phrase est lue separement)."""
    phrases = [p.strip() for p in re.split(r"(?<=[.!?…])\s+", texte) if p.strip()]
    morceaux: list[str] = []
    courant = ""
    for phrase in phrases:
        if courant and len(courant) + 1 + len(phrase) > taille:
            morceaux.append(courant)
            courant = phrase
        else:
            courant = (courant + " " + phrase).strip()
    if courant:
        morceaux.append(courant)
    return morceaux or [texte]


def _lire_moss(texte: str, arret: threading.Event) -> None:
    """Synthese avec la voix clonee (MOSS-TTS-Nano ONNX) puis lecture en memoire."""
    global _fin_lecture
    try:
        import numpy as np
        import winsound

        moteur = _charger_moss()
        if moteur is None:
            return
        for morceau in _decouper_texte(texte):
            if arret.is_set():
                return
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                chemin = tmp.name
            try:
                sortie = moteur.synthesize(
                    text=morceau,
                    prompt_audio_path=str(REFERENCE_CLONE),
                    output_audio_path=chemin,
                    sample_mode="fixed",
                    enable_wetext=False,
                    enable_normalize_tts_text=True,
                )
            finally:
                try:
                    os.remove(chemin)
                except OSError as exc:
                    journal.exception("voix_fichier_temporaire", exc)
            audio = np.asarray(sortie["waveform"], dtype=np.float32)
            if audio.ndim == 2:
                audio = audio.mean(axis=1)
            frequence = int(sortie["sample_rate"])
            pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2")
            tampon = io.BytesIO()
            with wave.open(tampon, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(frequence)
                w.writeframes(pcm.tobytes())
            if arret.is_set():
                return
            _fin_lecture = time.monotonic() + len(pcm) / frequence
            winsound.PlaySound(tampon.getvalue(), winsound.SND_MEMORY)
        _fin_lecture = 0.0
    except Exception:
        _fin_lecture = 0.0
        _lire_repli(texte, arret)


def _lire_repli(texte: str, arret: threading.Event) -> None:
    """Si la voix clonee echoue, lit avec Piper ou la voix Windows."""
    if arret.is_set():
        return
    if _piper_pret():
        _lire_piper(texte, arret)
    else:
        _lancer_sapi(texte)


def _lancer_sapi(texte: str) -> bool:
    """Lit `texte` avec la voix Windows (SAPI) via PowerShell."""
    global _processus_lecture
    script = (
        "Add-Type -AssemblyName System.Speech;"
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        "$t = [Console]::In.ReadToEnd();"
        "if ($t) { $s.Speak($t) }"
    )
    try:
        _processus_lecture = subprocess.Popen(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        _processus_lecture.stdin.write(str(texte).encode("utf-8"))
        _processus_lecture.stdin.close()
    except Exception:
        _processus_lecture = None
        return False
    return True


def lire(texte: str) -> bool:
    """Lit `texte` a voix haute, hors ligne : voix clonee MOSS, sinon Piper, sinon voix Windows (SAPI)."""
    global _processus_lecture, _fil_lecture, _arret_lecture
    arreter_lecture()
    texte = _texte_lisible(texte)
    if not texte:
        return False
    ok, _raison = lecture_disponible()
    if not ok:
        return False
    if _voix_clonee_pret():
        _arret_lecture = threading.Event()
        _fil_lecture = threading.Thread(
            target=_lire_moss, args=(texte, _arret_lecture), daemon=True
        )
        _fil_lecture.start()
        return True
    preparer_runtime_voix_py()
    if _piper_pret():
        _arret_lecture = threading.Event()
        _fil_lecture = threading.Thread(
            target=_lire_piper, args=(texte, _arret_lecture), daemon=True
        )
        _fil_lecture.start()
        return True
    return _lancer_sapi(texte)


def arreter_lecture() -> None:
    """Coupe la lecture en cours (MOSS, Piper ou SAPI)."""
    global _processus_lecture, _arret_lecture, _fin_lecture
    if _arret_lecture is not None:
        _arret_lecture.set()
        _arret_lecture = None
    _fin_lecture = 0.0
    if sys.platform == "win32":
        try:
            import winsound

            winsound.PlaySound(None, 0)
        except Exception as exc:
            journal.exception("voix_audio_windows", exc)
    processus, _processus_lecture = _processus_lecture, None
    if processus is not None and processus.poll() is None:
        try:
            processus.terminate()
        except Exception as exc:
            journal.exception("voix_processus", exc)


def lecture_en_cours() -> bool:
    if _fil_lecture is not None and _fil_lecture.is_alive():
        return True
    if _fin_lecture > time.monotonic():
        return True
    return _processus_lecture is not None and _processus_lecture.poll() is None
