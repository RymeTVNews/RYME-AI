"""Voix clonée (XTTS-v2) : le modèle tourne dans son propre environnement Python (.venv-voix) pour ne pas gêner le reste."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REF_DIR = Path(os.getenv("RYME_VOICE_REFS", ROOT / "voix" / "references"))
WORKER = Path(os.getenv("RYME_VOICE_WORKER", ROOT / "voix" / "worker.py"))
EXTS = (".wav", ".mp3", ".flac", ".ogg", ".m4a")


class VoiceCloneError(Exception):
    pass


def python_exe() -> Path:
    if os.getenv("RYME_VOICE_PYTHON"):
        return Path(os.environ["RYME_VOICE_PYTHON"])
    sub = "Scripts/python.exe" if sys.platform == "win32" else "bin/python"
    return ROOT / ".venv-voix" / sub


def list_voices() -> list:
    try:
        return sorted(p.stem for p in REF_DIR.iterdir() if p.is_file() and p.suffix.lower() in EXTS)
    except OSError:
        return []


def ref_path(name: str) -> Path:
    for p in REF_DIR.iterdir() if REF_DIR.is_dir() else []:
        if p.is_file() and p.stem == name and p.suffix.lower() in EXTS:
            return p
    raise VoiceCloneError(f"enregistrement de référence « {name} » introuvable dans {REF_DIR}")


def available() -> bool:
    return python_exe().is_file() and WORKER.is_file()


def synthesize_many(items, voice: str, speed: float = 0.95, lang: str = "fr", timeout: int = 1800) -> None:
    """items = [(texte, chemin_wav)]. Un seul chargement du modèle pour tous les textes."""
    if not available():
        raise VoiceCloneError("voix clonée non installée : lancez INSTALLER_VOIX.bat")
    ref = ref_path(voice)
    jobs = [{"text": " ".join(str(t).split())[:2000], "out": str(o)} for t, o in items if str(t).strip()]
    if not jobs:
        raise VoiceCloneError("texte vide")
    with tempfile.TemporaryDirectory() as tmp:
        jf = Path(tmp) / "travaux.json"
        jf.write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf-8")
        try:
            r = subprocess.run([str(python_exe()), str(WORKER), "--ref", str(ref), "--lang", lang, "--jobs", str(jf), "--vitesse", str(speed)],
                               capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace")
        except subprocess.TimeoutExpired:
            raise VoiceCloneError("la voix clonée a pris trop de temps")
    if r.returncode != 0:
        msg = (r.stderr or "").strip().splitlines()
        raise VoiceCloneError("la voix clonée a échoué : " + (msg[-1][:200] if msg else f"code {r.returncode}"))
    for j in jobs:
        if not Path(j["out"]).is_file():
            raise VoiceCloneError("la voix clonée n'a rien produit")


def synthesize(text: str, out, voice: str, speed: float = 0.95) -> None:
    synthesize_many([(text, out)], voice, speed)
