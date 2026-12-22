"""Voix locale de Sigma (0.0.5) : dictee en temps reel et lecture a voix haute.

Tout reste sur la machine :
- la dictee capte le micro avec QAudioSource (mono, 16 kHz), garde l'audio EN MEMOIRE
  seulement (jamais de fichier), et le transcrit avec un modele de parole local
  (faster-whisper, dossier `modeles/whisper-tiny`) ;
- la lecture utilise la voix clonee locale (XTTS, reference audio dans
  `modeles/voix_clonee/reference.wav` et moteur dans `modeles/voix_clonee/`),
  sinon la voix neuronale Piper (`modeles/piper/`), sinon la voix Windows (SAPI).
Aucune donnee ne part sur le reseau, meme si le mode en ligne est actif.

Le module s'importe sans QtMultimedia ni faster-whisper : s'il manque quelque chose,
`disponibilite()` le dit et l'interface grise le bouton, sans jamais planter.
"""
from __future__ import annotations

import importlib.util
import io
import os
import re
import subprocess
import sys
import threading
import time
import wave
from array import array

from PySide6.QtCore import QObject, QTimer, Signal

from chemins import DOSSIER_APP

FREQUENCE = 16000               # Hz, mono, 16 bits
OCTETS_PAR_SECONDE = FREQUENCE * 2
PAS = 1.0                       # une transcription par seconde d'audio recu
MAX_SEGMENT = 10.0              # au-dela, le texte du segment est « confirme » et l'audio repart a zero
SILENCE_RMS = 5                 # en dessous : silence (int16)
SILENCE_DUREE = 0.8             # secondes de silence qui confirment un segment
NOM_MODELE = "tiny"
DOSSIER_MODELE = DOSSIER_APP / "modeles" / "whisper-tiny"
DOSSIER_PIPER = DOSSIER_APP / "modeles" / "piper"
NOM_VOIX_PIPER = "fr_FR-siwis-medium"
FICHIER_PIPER = DOSSIER_PIPER / f"{NOM_VOIX_PIPER}.onnx"
DOSSIER_CLONE = DOSSIER_APP / "modeles" / "voix_clonee"
REFERENCE_CLONE = DOSSIER_CLONE / "reference.wav"
DOSSIER_XTTS = DOSSIER_CLONE / "xtts"
DOSSIER_PY_CLONE = DOSSIER_CLONE / "python"
MODELE_XTTS = "tts_models/multilingual/multi-dataset/xtts_v2"

# ------------------------------------------------------------ disponibilite
def _audio_present() -> bool:
    """Un module de capture audio est-il disponible (sounddevice, sinon QtMultimedia) ?"""
    for nom in ("sounddevice", "PySide6.QtMultimedia"):
        try:
            if importlib.util.find_spec(nom) is not None:
                return True
        except Exception:
            pass
    try:
        from PySide6 import QtMultimedia  # noqa: F401
        return True
    except Exception:
        return False


def disponibilite() -> tuple[bool, str]:
    """La dictee locale peut-elle demarrer ? (module audio, faster-whisper, modele)."""
    if not _audio_present():
        return False, ("La dictée a besoin du module audio de PySide6 (QtMultimedia), "
                       "absent ici.")
    if importlib.util.find_spec("faster_whisper") is None:
        return False, ("La dictée est indisponible : installe la dépendance avec "
                       "`pip install -r requirements-voix.txt`.")
    if not DOSSIER_MODELE.is_dir() or not any(DOSSIER_MODELE.iterdir()):
        return False, ("La dictée est indisponible : le modèle vocal est absent. "
                       "Lance `python installer_voix.py` (une seule fois).")
    return True, ""


def _piper_pret() -> bool:
    """Voix neuronale locale installee (module piper_tts + modele fr_FR-siwis-medium) ?"""
    if importlib.util.find_spec("piper_tts") is None:
        return False
    return FICHIER_PIPER.is_file() and FICHIER_PIPER.with_suffix(".onnx.json").is_file()


def _preparer_clone() -> None:
    """Rend le moteur XTTS (installe dans `modeles/voix_clonee/python`) importable."""
    if not DOSSIER_PY_CLONE.is_dir():
        return
    chemin = str(DOSSIER_PY_CLONE)
    if chemin in sys.path:
        sys.path.remove(chemin)
    sys.path.insert(0, chemin)
    if hasattr(os, "add_dll_directory"):
        for dossier in (DOSSIER_PY_CLONE, DOSSIER_PY_CLONE / "torch" / "lib",
                        DOSSIER_PY_CLONE / "torchaudio" / "lib"):
            if dossier.is_dir():
                try:
                    os.add_dll_directory(str(dossier))
                except Exception:
                    pass
    os.environ.setdefault("TTS_HOME", str(DOSSIER_XTTS))
    os.environ.setdefault("HF_HOME", str(DOSSIER_XTTS))
    os.environ.setdefault("COQUI_TOS_AGREED", "1")


def _voix_clonee_pret() -> bool:
    """Voix clonee prete : reference audio, modele XTTS et moteur importable ?"""
    if not REFERENCE_CLONE.is_file() or not DOSSIER_XTTS.is_dir():
        return False
    if not any(DOSSIER_XTTS.rglob("model.pth")):
        return False
    try:
        _preparer_clone()
        return importlib.util.find_spec("TTS") is not None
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
    try:
        import numpy as np
        from faster_whisper import WhisperModel
    except Exception as exc:
        raise RuntimeError(
            "La dictée est indisponible : installe la dépendance avec "
            "`pip install -r requirements-voix.txt`.") from exc
    if _transcripteur is None:
        if not DOSSIER_MODELE.is_dir():
            raise RuntimeError(
                "La dictée est indisponible : le modèle vocal est absent. "
                "Lance `python installer_voix.py` (une seule fois).")
        _transcripteur = WhisperModel(str(DOSSIER_MODELE), device="cpu", compute_type="int8")
    flottants = np.frombuffer(donnees[: len(donnees) // 2 * 2], dtype="<i2").astype("float32")
    flottants = flottants / 32768.0
    niveau = _rms(donnees)
    if niveau > 8:                  # micro faible : on remonte le signal avant Whisper
        flottants = flottants * min(40.0, 3000.0 / niveau)
    segments, _info = _transcripteur.transcribe(
        flottants, language=(langue or "fr"), beam_size=1, vad_filter=False)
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

        self._flux = sd.InputStream(samplerate=FREQUENCE, channels=1, dtype="int16",
                                    blocksize=int(FREQUENCE * 0.05), callback=rappel)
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
            except Exception:
                pass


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
    except Exception:
        pass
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
        self._source = source          # fourni par les tests (faux micro)
        self._transcribe = transcribe or transcrire
        self._langue = langue or "fr"
        self._ecoute = False
        self._appareil = None
        self._segment = bytearray()
        self._confirme = ""
        self._dernier = ""
        self.en_pause = False
        self.volume = 0.0              # niveau du dernier morceau (anime l'ecran d'ecoute)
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
        except Exception as exc:   # jamais de plantage : un message clair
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
        if not self.en_pause:    # en pause, le micro est deja coupe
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
        except Exception:
            pass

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
        fin_audio = self._segment[-int(SILENCE_DUREE * OCTETS_PAR_SECONDE):]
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
_voix_xtts = None
_cond_xtts = None
_fil_lecture = None
_arret_lecture = None
_fin_lecture = 0.0


def _charger_piper():
    global _voix_piper
    if _voix_piper is None and _piper_pret():
        from piper_tts import PiperVoice
        _voix_piper = PiperVoice.load(str(FICHIER_PIPER))
    return _voix_piper


def _vers_flottant(obj):
    """Remet en float32 les tenseurs float16 du modele (poids stockes en float16)."""
    import torch
    if isinstance(obj, torch.Tensor):
        return obj.float() if obj.dtype == torch.float16 else obj
    if isinstance(obj, dict):
        return type(obj)((cle, _vers_flottant(valeur)) for cle, valeur in obj.items())
    if isinstance(obj, list):
        return [_vers_flottant(valeur) for valeur in obj]
    if isinstance(obj, tuple):
        return tuple(_vers_flottant(valeur) for valeur in obj)
    return obj


def _charger_xtts():
    """Charge le modele XTTS (voix clonee) une seule fois, en local."""
    global _voix_xtts
    if _voix_xtts is None and _voix_clonee_pret():
        _preparer_clone()
        import torch
        from TTS.api import TTS
        charger = torch.load

        def charger_flottant(*args, **kwargs):
            return _vers_flottant(charger(*args, **kwargs))

        torch.load = charger_flottant
        try:
            _voix_xtts = TTS(MODELE_XTTS).to("cpu")
        finally:
            torch.load = charger
    return _voix_xtts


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
        duree = octets / max(1, premier.sample_rate * premier.sample_width * premier.sample_channels)
        if not arret.is_set():
            _fin_lecture = time.monotonic() + duree
            winsound.PlaySound(tampon.getvalue(), winsound.SND_MEMORY)
            _fin_lecture = 0.0
    except Exception:
        _fin_lecture = 0.0


def _decouper_texte(texte: str, taille: int = 280) -> list[str]:
    """Decoupe un texte long en phrases (XTTS limite la longueur par passage)."""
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


def _lire_xtts(texte: str, arret: threading.Event) -> None:
    """Synthese avec la voix clonee (XTTS) puis lecture en memoire (aucun fichier)."""
    global _fin_lecture, _cond_xtts
    try:
        import numpy as np
        import winsound
        modele = _charger_xtts()
        if modele is None:
            return
        modele_xtts = modele.synthesizer.tts_model
        if _cond_xtts is None:
            _cond_xtts = modele_xtts.get_conditioning_latents(
                audio_path=[str(REFERENCE_CLONE)])
        gpt_cond, speaker_embedding = _cond_xtts
        audio = []
        for morceau in _decouper_texte(texte):
            if arret.is_set():
                return
            sortie = modele_xtts.inference(morceau, "fr", gpt_cond, speaker_embedding)
            audio.append(np.asarray(sortie["wav"], dtype=np.float32))
        if arret.is_set() or len(audio) == 0:
            return
        frequence = int(getattr(modele.synthesizer, "output_sample_rate", 24000) or 24000)
        for morceau_audio in audio:
            if arret.is_set():
                return
            pcm = (np.clip(morceau_audio, -1.0, 1.0) * 32767).astype("<i2")
            tampon = io.BytesIO()
            with wave.open(tampon, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(frequence)
                w.writeframes(pcm.tobytes())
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
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        _processus_lecture.stdin.write(str(texte).encode("utf-8"))
        _processus_lecture.stdin.close()
    except Exception:
        _processus_lecture = None
        return False
    return True


def lire(texte: str) -> bool:
    """Lit `texte` a voix haute, hors ligne : voix clonee XTTS, sinon Piper, sinon voix Windows (SAPI)."""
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
            target=_lire_xtts, args=(texte, _arret_lecture), daemon=True)
        _fil_lecture.start()
        return True
    if _piper_pret():
        _arret_lecture = threading.Event()
        _fil_lecture = threading.Thread(
            target=_lire_piper, args=(texte, _arret_lecture), daemon=True)
        _fil_lecture.start()
        return True
    return _lancer_sapi(texte)


def arreter_lecture() -> None:
    """Coupe la lecture en cours (XTTS, Piper ou SAPI)."""
    global _processus_lecture, _arret_lecture, _fin_lecture
    if _arret_lecture is not None:
        _arret_lecture.set()
        _arret_lecture = None
    _fin_lecture = 0.0
    if sys.platform == "win32":
        try:
            import winsound
            winsound.PlaySound(None, 0)
        except Exception:
            pass
    processus, _processus_lecture = _processus_lecture, None
    if processus is not None and processus.poll() is None:
        try:
            processus.terminate()
        except Exception:
            pass


def lecture_en_cours() -> bool:
    if _fil_lecture is not None and _fil_lecture.is_alive():
        return True
    if _fin_lecture > time.monotonic():
        return True
    return _processus_lecture is not None and _processus_lecture.poll() is None
