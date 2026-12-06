"""Fichiers importés depuis l'interface : sauvegarde + extraction du texte pour le modèle."""
import base64
import binascii
import re
from pathlib import Path
from . import config, extract, vision

MAX_FILES = 5


def _safe_name(name: str) -> str:
    base = re.sub(r"[^\w.\- ]", "_", Path(name or "").name).strip(" .")[:100]
    return base or "fichier"


def reference_text(files: list[dict], limit: int = 700):
    """Décrit les fichiers joints pour servir de référence à une création d'image/vidéo.
    Renvoie (texte utile ou "", remarque pour l'utilisateur ou "")."""
    parts, note = [], ""
    for f in files[:MAX_FILES]:
        name = _safe_name(f.get("name", ""))
        try:
            data = base64.b64decode(f.get("data", ""), validate=False)
        except (binascii.Error, ValueError):
            continue
        if not data or len(data) > config.MAX_UPLOAD_BYTES:
            continue
        text = extract.extract(name, data, vision.describe).strip()
        if text.startswith("(") and text.endswith(")"):
            note = "Image jointe non analysée : " + text.strip("()")
        elif text:
            parts.append(text[:limit])
    return "\n".join(parts)[:limit], note


def build_message(s, files: list[dict], question: str) -> str:
    """Renvoie le message à donner au modèle : fichiers joints (texte extrait) + question."""
    if not files:
        return question
    uploads = s.root / "uploads_ryme"
    uploads.mkdir(exist_ok=True)
    parts = []
    for f in files[:MAX_FILES]:
        name = _safe_name(f.get("name", ""))
        try:
            data = base64.b64decode(f.get("data", ""), validate=False)
        except (binascii.Error, ValueError):
            parts.append(f"[Fichier joint : {name} - données illisibles]")
            continue
        if len(data) > config.MAX_UPLOAD_BYTES:
            parts.append(f"[Fichier joint : {name} - trop gros ({len(data) // 1_000_000} Mo, maximum {config.MAX_UPLOAD_BYTES // 1_000_000} Mo)]")
            continue
        (uploads / name).write_bytes(data)
        text = extract.extract(name, data, vision.describe)
        saved = ""
        if Path(name).suffix.lower() not in {".txt", ".md", ".csv", ".json", ".py", ".js", ".html", ".css", ".log"}:
            (uploads / (name + ".txt")).write_text(text, encoding="utf-8")
            saved = f"; texte complet lisible avec read_file : uploads_ryme/{name}.txt"
        else:
            saved = f"; fichier complet lisible avec read_file : uploads_ryme/{name}"
        shown = text[:config.MAX_FILE_CHARS]
        cut = ", début seulement" if len(text) > len(shown) else ""
        parts.append(f"[Fichier joint : {name} ({len(data)} octets){cut}{saved}]\n```\n{shown}\n```")
    q = question.strip() or "Résume ce contenu."
    return "\n\n".join(parts) + "\n\n" + q
