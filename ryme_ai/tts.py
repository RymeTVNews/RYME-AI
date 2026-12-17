"""Synthèse vocale (narration) 100% locale.

Synthétise la parole à partir de texte en utilisant la librairie **espeak-ng**
appliquée directement via ctypes (fournie par `espeakng-loader`, aucune
dépendance système ni binaire requis). Plusieurs stratégies de repli :
  1. librairie espeak-ng via ctypes (espeakng-loader) — prioritaire, sans binaire.
  2. binaire espeak-ng / espeak (subprocess).
  3. pyttsx3 si installé.

Le résultat est un WAV 16-bit mono 22050 Hz, mixable avec la musique et les
bruitages.
"""
from __future__ import annotations

import ctypes
import io
import logging
import os
import subprocess
import wave

import numpy as np

log = logging.getLogger("ryme.tts")

# constantes espeak-ng (indices des paramètres)
ESPEAK_RATE = 1
ESPEAK_VOLUME = 2
ESPEAK_PITCH = 3
ESPEAK_WORDGAP = 7

_lib = None
_initialized = False
_samples_buf: list[int] = []
_cb_ref = None  # garde la référence au CFUNCTYPE pour éviter le GC


def _load_library():
    """Charge libespeak-ng via espeakng-loader (sans binaire système)."""
    global _lib
    if _lib is not None:
        return _lib
    try:
        import espeakng_loader
        path = espeakng_loader.get_library_path()
        _lib = ctypes.CDLL(path)
        # espeak_Initialize(output, buflength, path, options) -> samplerate
        _lib.espeak_Initialize.argtypes = [ctypes.c_int, ctypes.c_int,
                                           ctypes.c_char_p, ctypes.c_int]
        _lib.espeak_Initialize.restype = ctypes.c_int
        _lib.espeak_SetVoiceByName.argtypes = [ctypes.c_char_p]
        _lib.espeak_SetVoiceByName.restype = ctypes.c_int
        _lib.espeak_SetSynthCallback.argtypes = [ctypes.c_void_p]
        _lib.espeak_SetSynthCallback.restype = ctypes.c_int
        # espeak_Synth(text, size, position, position_type, end_position,
        #              flags, unique_identifier, user_data) -> espeak_ERROR
        _lib.espeak_Synth.argtypes = [
            ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint, ctypes.c_int,
            ctypes.c_uint, ctypes.c_uint,
            ctypes.POINTER(ctypes.c_uint), ctypes.c_void_p,
        ]
        _lib.espeak_Synth.restype = ctypes.c_int
        _lib.espeak_Synchronize.argtypes = []
        _lib.espeak_Synchronize.restype = ctypes.c_int
        _lib.espeak_SetParameter.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int]
        _lib.espeak_SetParameter.restype = ctypes.c_int
        return _lib
    except Exception as exc:
        log.debug("libespeak-ng non chargée : %s", exc)
        _lib = None
        return None


def _init():
    global _initialized
    if _initialized:
        return True
    lib = _load_library()
    if lib is None:
        return False
    try:
        import espeakng_loader
        data_path = espeakng_loader.get_data_path()
    except Exception:
        data_path = None
    # mode 1 = AUDIO_OUTPUT_RETRIEVAL (les samples sont capturés par callback)
    sr = lib.espeak_Initialize(1, 0, data_path.encode() if data_path else None, 0)
    if sr <= 0:
        return False
    _set_callback()
    _initialized = True
    return True


# --- callback de synthèse (collecte les samples 16-bit) ---
@ctypes.CFUNCTYPE(ctypes.c_int, ctypes.POINTER(ctypes.c_short), ctypes.c_int,
                 ctypes.c_void_p)
def _synth_callback(wav_ptr, numsamples, events_ptr):
    global _samples_buf
    if numsamples > 0 and wav_ptr:
        p = ctypes.cast(wav_ptr, ctypes.POINTER(ctypes.c_short))
        for i in range(numsamples):
            _samples_buf.append(int(p[i]))
    return 0


def _set_callback():
    global _cb_ref
    lib = _load_library()
    if lib is None:
        return
    _cb_ref = _synth_callback  # garde la référence
    lib.espeak_SetSynthCallback(ctypes.cast(_cb_ref, ctypes.c_void_p))


def _synth_ctypes(text: str, voice: str, rate: int, volume: int, pitch: int) -> bytes | None:
    if not _init():
        return None
    global _samples_buf
    _samples_buf = []
    lib = _load_library()
    # voix (espeak-ng accepte des codes simplifiés : fr, en, es, de, it…)
    voice_name = voice or "fr"
    try:
        lib.espeak_SetVoiceByName(voice_name.encode())
    except Exception:
        try:
            lib.espeak_SetVoiceByName(b"fr")
        except Exception:
            pass
    lib.espeak_SetParameter(ESPEAK_RATE, int(rate), 0)
    lib.espeak_SetParameter(ESPEAK_VOLUME, int(volume), 0)
    lib.espeak_SetParameter(ESPEAK_PITCH, int(pitch), 0)
    data = text.encode("utf-8")
    lib.espeak_Synth(data, len(data), 0, 0, 0, 0, None, None)
    lib.espeak_Synchronize()
    if not _samples_buf:
        return None
    pcm = np.array(_samples_buf, dtype=np.int16)
    return _to_wav(pcm)


def _synth_binary(text: str, voice: str, rate: int, volume: int, pitch: int) -> bytes | None:
    """Repli : binaire espeak-ng / espeak."""
    for exe in ("espeak-ng", "espeak"):
        try:
            r = subprocess.run(
                [exe, "-v", voice or "fr", "-s", str(int(rate)), "-p", str(int(pitch)),
                 "-w", "/dev/stdout", text],
                capture_output=True, timeout=60,
            )
            if r.returncode == 0 and r.stdout:
                return r.stdout
        except (FileNotFoundError, subprocess.TimeoutExpired):
            continue
    return None


def _synth_pyttsx(text: str) -> bytes | None:
    try:
        import pyttsx3
        engine = pyttsx3.init()
        import tempfile
        path = tempfile.NamedTemporaryFile(suffix=".wav", delete=False).name
        engine.save_to_file(text, path)
        engine.runAndWait()
        with open(path, "rb") as f:
            data = f.read()
        os.unlink(path)
        return data
    except Exception:
        return None


def _to_wav(pcm: np.ndarray) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(22050)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


def synthesize(text: str, voice: str = "fr", rate: int = 160,
               volume: int = 100, pitch: int = 50) -> bytes | None:
    """Synthétise `text` en parole (WAV 16-bit). Renvoie None si impossible."""
    if not text.strip():
        return None
    # 1) librairie espeak-ng (ctypes)
    try:
        wav = _synth_ctypes(text, voice, rate, volume, pitch)
        if wav:
            return wav
    except Exception as exc:
        log.debug("synth ctypes échouée : %s", exc)
    # 2) binaire
    wav = _synth_binary(text, voice, rate, volume, pitch)
    if wav:
        return wav
    # 3) pyttsx3
    wav = _synth_pyttsx(text)
    if wav:
        return wav
    log.warning("Aucun moteur TTS local disponible pour la narration.")
    return None


def status() -> dict:
    lib_ok = _load_library() is not None
    binary = any(_binary_exists(e) for e in ("espeak-ng", "espeak"))
    pyttsx = _pyttsx_available()
    available = lib_ok or binary or pyttsx
    return {
        "available": available,
        "engines": {
            "espeak-ng-lib": lib_ok,
            "espeak-binary": binary,
            "pyttsx3": pyttsx,
        },
        "format": "wav/16-bit",
        "default_voice": "fr",
    }


def _binary_exists(exe: str) -> bool:
    from shutil import which
    return which(exe) is not None


def _pyttsx_available() -> bool:
    try:
        import pyttsx3  # noqa: F401
        return True
    except Exception:
        return False
