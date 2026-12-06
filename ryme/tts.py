"""Voix locale : synthèse vocale Windows (SAPI, via PowerShell) — aucune installation, aucun envoi sur internet.
Sur Linux/macOS (développement) : espeak-ng s'il est présent."""
import os
import shutil
import subprocess
import sys
import wave
from pathlib import Path


class TtsError(Exception):
    pass


_PS = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
       "$vs = @($s.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -like 'fr*' }); "
       "if ($env:RYME_TTS_GENDER) { $m = @($vs | Where-Object { $_.VoiceInfo.Gender -eq $env:RYME_TTS_GENDER }); if ($m.Count -gt 0) { $vs = $m } }; "
       "if ($vs.Count -eq 0) { exit 3 }; $s.SelectVoice($vs[0].VoiceInfo.Name); $s.Rate = [int]$env:RYME_TTS_RATE; "
       "$s.SetOutputToWaveFile($env:RYME_TTS_OUT); $s.Speak($env:RYME_TTS_TEXT); $s.Dispose()")
GENDER = {"femme": "Female", "homme": "Male"}


def _engine():
    if sys.platform == "win32":
        return "sapi" if shutil.which("powershell") or shutil.which("powershell.exe") else None
    return "espeak" if (shutil.which("espeak-ng") or shutil.which("espeak")) else None


def available() -> bool:
    return _engine() is not None


def wav_duration(path) -> float:
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / float(w.getframerate())


def synthesize(text: str, out: Path, voice: str = "") -> float:
    """Écrit un fichier WAV et renvoie sa durée en secondes. Lève TtsError avec un message lisible."""
    if voice.startswith("clone:"):
        from . import voice_clone
        try:
            voice_clone.synthesize(text, out, voice[6:])
            return wav_duration(out)
        except (voice_clone.VoiceCloneError, wave.Error, EOFError, OSError) as e:
            raise TtsError(str(e))
    eng, out = _engine(), Path(out)
    text = " ".join(str(text).split())[:400]
    if not text:
        raise TtsError("texte vide")
    try:
        if eng == "sapi":
            env = dict(os.environ, RYME_TTS_TEXT=text, RYME_TTS_OUT=str(out), RYME_TTS_RATE=os.getenv("RYME_VOICE_RATE", "0"),
                       RYME_TTS_GENDER=GENDER.get(voice, ""))
            r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", _PS], env=env,
                               capture_output=True, text=True, timeout=90)
            if r.returncode == 3:
                raise TtsError("aucune voix française installée dans Windows (Paramètres > Heure et langue > Voix > Ajouter des voix)")
            if r.returncode != 0:
                raise TtsError("la synthèse vocale Windows a échoué : " + (r.stderr or "")[:150])
        elif eng == "espeak":
            exe = shutil.which("espeak-ng") or shutil.which("espeak")
            r = subprocess.run([exe, "-v", "fr", "-w", str(out), "--", text], capture_output=True, text=True, timeout=60)
            if r.returncode != 0:
                raise TtsError("espeak a échoué")
        else:
            raise TtsError("aucun moteur de voix disponible sur cet ordinateur")
        return wav_duration(out)
    except (subprocess.TimeoutExpired, wave.Error, EOFError, FileNotFoundError, OSError) as e:
        raise TtsError(f"voix indisponible ({type(e).__name__})")
