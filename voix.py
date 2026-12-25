"""Voix de Sigma, sans modele vocal a installer.

Sans cle (par defaut, gratuit) : saisie vocale de Windows (Win+H, cloud Microsoft)
pour dicter, voix de Windows (SAPI) pour lire.
Avec une cle Gemini (facultative), pour une voix plus naturelle :
- Dictee : le micro est capte en memoire (16 kHz mono, jamais de fichier) ; chaque
  phrase, coupee sur un silence, est envoyee a `gemini-3.5-transcribe`.
- Lecture : la reponse est envoyee a `gemini-3.8-flash-tts`, qui rend un WAV joue
  en memoire.

L'audio et le texte lu quittent donc la machine, vers Google, avec la cle de
l'utilisateur. Les controles (entreprise, reseau coupe, donnees personnelles)
sont faits par `barre_voix` avant l'envoi.
"""

from __future__ import annotations
import journal

import base64
import importlib.util
import io
import json
import queue
import re
import subprocess
import sys
import threading
import urllib.error
import urllib.request
import wave
from array import array

from PySide6.QtCore import QObject, QTimer, Signal

import reseau

API = "https://generativelanguage.googleapis.com/v1beta/models/"
MODELE_DICTEE = "gemini-3.5-transcribe"
MODELE_LECTURE = "gemini-3.8-flash-tts"
VOIX = ("Kore", "Aoede", "Leda", "Puck", "Charon")
CODES_LANGUE = {"fr": "fr-FR", "en": "en-US"}

FREQUENCE = 16000  # Hz, mono, 16 bits
OCTETS_PAR_SECONDE = FREQUENCE * 2
MAX_SEGMENT = 20.0  # sans silence, on envoie quand meme apres ce delai
SEUIL_VOIX = 80  # niveau efficace au-dessus duquel on considere que quelqu'un parle
SILENCE_DUREE = 0.8  # secondes de silence qui terminent une phrase


def _appeler(modele: str, corps: dict, cle: str, delai: float = 30.0) -> list:
    """Un appel generateContent ; rend les « parts » de la reponse."""
    url = f"{API}{modele}:generateContent"
    reseau.verifier(url)
    requete = urllib.request.Request(
        url,
        data=json.dumps(corps).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": cle},
    )
    try:
        with urllib.request.urlopen(requete, timeout=delai) as reponse:
            donnees = json.load(reponse)
    except urllib.error.HTTPError as exc:
        journal.evenement("voix_cloud_http", code=exc.code)
        if exc.code in (401, 403):
            raise RuntimeError("Clé Gemini refusée : vérifie-la dans Réglages → Voix.") from exc
        if exc.code == 429:
            raise RuntimeError("Quota Gemini atteint : réessaie dans une minute.") from exc
        raise RuntimeError(f"Le service vocal a répondu par une erreur ({exc.code}).") from exc
    except OSError as exc:
        raise RuntimeError("Service vocal injoignable : vérifie la connexion.") from exc
    candidats = donnees.get("candidates") or [{}]
    return (candidats[0].get("content") or {}).get("parts") or []


def _wav(pcm: bytes, frequence: int) -> bytes:
    tampon = io.BytesIO()
    with wave.open(tampon, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(frequence)
        w.writeframes(pcm)
    return tampon.getvalue()


def transcrire(donnees: bytes, langue: str = "fr", cle: str = "") -> str:
    """Transcrit un morceau d'audio (PCM 16 kHz mono 16 bits)."""
    if not donnees:
        return ""
    audio = base64.b64encode(_wav(donnees, FREQUENCE)).decode("ascii")
    corps = {
        "contents": [{"parts": [{"inlineData": {"mimeType": "audio/wav", "data": audio}}]}],
        "generationConfig": {
            "audioTranscriptionConfig": {"languageCodes": [CODES_LANGUE.get(langue, "fr-FR")]}
        },
    }
    parts = _appeler(MODELE_DICTEE, corps, cle)
    return " ".join(str(p.get("text", "")).strip() for p in parts).strip()


def synthetiser(texte: str, cle: str, voix: str = VOIX[0]) -> bytes:
    """Rend le texte lu, au format WAV."""
    corps = {
        "contents": [{"role": "user", "parts": [{"text": texte}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"voice": voix if voix in VOIX else VOIX[0]}},
        },
    }
    for part in _appeler(MODELE_LECTURE, corps, cle, delai=60.0):
        if "inlineData" in part:
            son = base64.b64decode(part["inlineData"]["data"])
            return son if son[:4] == b"RIFF" else _wav(son, 24000)
    raise RuntimeError("Le service vocal n'a pas renvoyé de son.")


def _audio_present() -> bool:
    return any(importlib.util.find_spec(m) for m in ("sounddevice", "PySide6.QtMultimedia"))


def disponibilite() -> tuple[bool, str]:
    """La dictee peut-elle demarrer ? (il faut seulement de quoi capter le micro)."""
    if not _audio_present():
        return False, "La dictée a besoin du module audio de PySide6 (QtMultimedia), absent ici."
    return True, ""


def lecture_disponible() -> tuple[bool, str]:
    """La lecture passe par le lecteur audio de Windows."""
    if sys.platform != "win32":
        return False, "La lecture à voix haute utilise le son de Windows : indisponible ici."
    return True, ""


# ------------------------------------------------------------ sans cle : Windows
def dictee_windows() -> bool:
    """Ouvre la saisie vocale de Windows (Win+H) : gratuite, sans cle, cloud Microsoft.

    Le texte est saisi par Windows dans le champ qui a le focus.
    """
    if sys.platform != "win32":
        return False
    import ctypes

    appuyer = getattr(ctypes, "windll").user32.keybd_event
    ctrl, maj, windows, h, relache = 0x11, 0x10, 0x5B, 0x48, 0x2
    for touche in (ctrl, maj):  # encore enfoncees si on vient du raccourci Ctrl+Maj+Espace
        appuyer(touche, 0, relache, 0)
    appuyer(windows, 0, 0, 0)
    appuyer(h, 0, 0, 0)
    appuyer(h, 0, relache, 0)
    appuyer(windows, 0, relache, 0)
    return True


def lire_windows(texte: str) -> bool:
    """Lit avec la voix installee dans Windows (SAPI), en francais si disponible."""
    global _processus_lecture, derniere_erreur
    arreter_lecture()
    texte = _texte_lisible(texte)
    if not texte or sys.platform != "win32":
        return False
    derniere_erreur = ""
    script = (
        "Add-Type -AssemblyName System.Speech;"
        "[Console]::InputEncoding = [System.Text.Encoding]::UTF8;"
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        "try { $s.SelectVoiceByHints('NotSet', 'NotSet', 0, "
        "[System.Globalization.CultureInfo]'fr-FR') } catch {};"
        "$t = [Console]::In.ReadToEnd();"
        "if ($t) { $s.Speak($t) }"
    )
    try:
        _processus_lecture = subprocess.Popen(
            ["powershell", "-NoProfile", "-Command", script],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        _processus_lecture.stdin.write(texte.encode("utf-8"))
        _processus_lecture.stdin.close()
    except OSError as exc:
        journal.exception("voix_windows", exc)
        _processus_lecture = None
        return False
    return True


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
    """Capte le micro et transcrit chaque phrase dans un fil a part.

    Signaux :
    - `provisoire(texte)` : texte dicte jusqu'ici ;
    - `confirme(texte)` : le meme, une fois une phrase transcrite ;
    - `erreur(message)` : probleme lisible (micro, cle, reseau...).
    """

    provisoire = Signal(str)
    confirme = Signal(str)
    erreur = Signal(str)
    etat = Signal(bool)
    _resultat = Signal(int, str, str)  # session, texte, erreur

    def __init__(self, parent=None, source=None, transcribe=None, langue="fr", cle=None):
        super().__init__(parent)
        self._parent = parent
        self._source = source  # fourni par les tests (faux micro)
        self._cle = cle or (lambda: "")
        self._transcribe = transcribe or (lambda d, lg: transcrire(d, lg, self._cle()))
        self._langue = langue or "fr"
        self._ecoute = False
        self._appareil = None
        self._segment = bytearray()
        self._parle = False
        self._confirme = ""
        self._session = 0
        self.attente = 0  # phrases envoyees, pas encore revenues
        self.en_pause = False
        self.volume = 0.0  # niveau du dernier morceau (anime l'ecran d'ecoute)
        self._file: queue.Queue = queue.Queue()
        self._fil = None
        self._resultat.connect(self._recevoir)
        self._timer = QTimer(self, interval=100, timeout=self._lire)

    @property
    def ecoute(self) -> bool:
        return self._ecoute

    def definir_langue(self, langue: str) -> None:
        if langue:
            self._langue = langue

    def disponible(self) -> tuple[bool, str]:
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
        self._session += 1
        self.attente = 0
        self._segment = bytearray()
        self._parle = False
        self._confirme = ""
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
        self._envoyer_segment()
        self.etat.emit(False)

    def mettre_en_pause(self) -> None:
        """Coupe vraiment le micro, sans perdre le texte deja dicte."""
        if not self._ecoute or self.en_pause:
            return
        self._timer.stop()
        self._appareil = None
        self._couper_source()
        self.en_pause = True
        self._envoyer_segment()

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

    def traiter(self, donnees: bytes) -> None:
        """Ajoute de l'audio ; une phrase part au cloud quand un silence la termine."""
        if not donnees or self.en_pause:
            return
        self.volume = _rms(donnees)
        self._parle = self._parle or self.volume >= SEUIL_VOIX
        self._segment.extend(donnees)
        if not self._parle:  # rien a envoyer : on ne garde qu'une seconde d'amorce
            del self._segment[:-OCTETS_PAR_SECONDE]
            return
        fin = self._segment[-int(SILENCE_DUREE * OCTETS_PAR_SECONDE) :]
        if _rms(fin) < SEUIL_VOIX or len(self._segment) >= MAX_SEGMENT * OCTETS_PAR_SECONDE:
            self._envoyer_segment()

    def _envoyer_segment(self) -> None:
        segment, self._segment = bytes(self._segment), bytearray()
        parle, self._parle = self._parle, False
        self.volume = 0.0
        if not parle:
            return
        if self._fil is None:
            self._fil = threading.Thread(target=self._travailler, daemon=True)
            self._fil.start()
        self.attente += 1
        self._file.put((self._session, segment, self._langue))

    def _travailler(self) -> None:
        """Un seul fil : les phrases reviennent dans l'ordre ou elles ont ete dites."""
        while True:
            session, segment, langue = self._file.get()
            try:
                texte, probleme = str(self._transcribe(segment, langue) or "").strip(), ""
            except Exception as exc:
                texte, probleme = "", str(exc)
            try:
                self._resultat.emit(session, texte, probleme)
            except RuntimeError:
                return  # fenetre fermee pendant l'appel

    def _recevoir(self, session: int, texte: str, probleme: str) -> None:
        if session != self._session:
            return
        self.attente -= 1
        if probleme:
            self.erreur.emit(probleme)
            return
        if texte:
            self._confirme = (self._confirme + " " + texte).strip()
        self.provisoire.emit(self._confirme)
        self.confirme.emit(self._confirme)


# ------------------------------------------------------------ lecture
_fil_lecture = None
_arret_lecture = None
derniere_erreur = ""
_processus_lecture = None


def _texte_lisible(texte: str) -> str:
    """Retire le balisage Markdown pour une lecture naturelle."""
    t = re.sub(r"```.*?```", " ", str(texte or ""), flags=re.S)
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"[*_`#>]+", "", t)
    return re.sub(r"\s+", " ", t).strip()


def _decouper_texte(texte: str, taille: int = 1200) -> list[str]:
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


def _jouer(texte: str, cle: str, voix: str, arret: threading.Event) -> None:
    global derniere_erreur
    try:
        import winsound

        for morceau in _decouper_texte(texte):
            if arret.is_set():
                return
            son = synthetiser(morceau, cle, voix)
            if arret.is_set():
                return
            winsound.PlaySound(son, winsound.SND_MEMORY)
    except Exception as exc:
        journal.exception("voix_lecture_cloud", exc)
        derniere_erreur = str(exc)


def lire(texte: str, cle: str, voix: str = VOIX[0]) -> bool:
    """Lit `texte` a voix haute avec la voix cloud choisie."""
    global _fil_lecture, _arret_lecture, derniere_erreur
    arreter_lecture()
    texte = _texte_lisible(texte)
    if not texte or not cle or not lecture_disponible()[0]:
        return False
    derniere_erreur = ""
    _arret_lecture = threading.Event()
    _fil_lecture = threading.Thread(
        target=_jouer, args=(texte, cle, voix, _arret_lecture), daemon=True
    )
    _fil_lecture.start()
    return True


def arreter_lecture() -> None:
    global _arret_lecture, _processus_lecture
    processus, _processus_lecture = _processus_lecture, None
    if processus is not None and processus.poll() is None:
        processus.terminate()
    if _arret_lecture is not None:
        _arret_lecture.set()
        _arret_lecture = None
    if sys.platform == "win32":
        try:
            import winsound

            winsound.PlaySound(None, 0)
        except Exception as exc:
            journal.exception("voix_audio_windows", exc)


def lecture_en_cours() -> bool:
    if _processus_lecture is not None and _processus_lecture.poll() is None:
        return True
    return _fil_lecture is not None and _fil_lecture.is_alive() and _arret_lecture is not None
