"""Fonctions appelées par les routes /api/media/* (validation des demandes, bibliothèque, import d'images)."""
import base64
import re
import time
from pathlib import Path
from .. import config, tts, voice_clone
from . import models as M, pipeline as P, storyboard, enhance, diagnostic, sizes, styles, presets, montage

IMG_MAGIC = ((b"\x89PNG", ".png"), (b"\xff\xd8\xff", ".jpg"), (b"RIFF", ".webp"))
ASPECTS = tuple(sizes.ASPECTS)
MOODS = ('ambient', 'uplifting', 'epic', 'calme')
MOTIONS = ('auto', 'ia', 'images')


def _txt(v, n=1500):
    return " ".join(str(v or "").split())[:n]


def _num(v, lo, hi, default):
    try:
        return max(lo, min(hi, float(v)))
    except (TypeError, ValueError):
        return default


def _seed(v):
    try:
        return int(v) if v not in (None, "", -1, "-1") else None
    except (TypeError, ValueError):
        return None


def clean_params(kind: str, p: dict) -> dict:
    """Ne garde que les réglages connus, bornés."""
    p = p or {}
    aspect = p.get("aspect") if p.get("aspect") in ASPECTS else "16:9"
    out = {"prompt": _txt(p.get("prompt")), "hd": bool(p.get("hd", False)), "grade": bool(p.get("grade", False)), "enhance": bool(p.get("enhance", True)), "seed": _seed(p.get("seed")),
           "style": p.get("style") if p.get("style") in styles.STYLES_BY_ID else None}
    if _txt(p.get("negative"), 300):
        out["negative"] = _txt(p.get("negative"), 300)
    if kind == "image":
        out.update(aspect=p.get("aspect") if p.get("aspect") in ASPECTS else "1:1", count=int(_num(p.get("count"), 1, 4, 1)),
                   quality=p.get("quality") if p.get("quality") in ("rapide", "standard", "haute") else "standard")
    elif kind in ("edit", "upscale"):
        out.update(strength=_num(p.get("strength"), 0.2, 0.95, 0.6), factor=2)
        out["image"] = _txt(p.get("image"), 200)
        P.media_path(out["image"])   # lève ValueError si le fichier n'existe pas / hors dossier
    elif kind == "video_enhance":
        out["video"] = _txt(p.get("video"), 200)
        P.media_path(out["video"])
        out["prompt"] = "Vidéo améliorée"
    elif kind == "video":
        out.update(aspect=aspect, seconds=_num(p.get("seconds"), 2, 10, 5), motion=p.get("motion") if p.get("motion") in MOTIONS else "auto",
                   kb=p.get("kb") if p.get("kb") in montage.KB_MODES else None)
        out["image"] = _txt(p.get("image"), 200)
        if out["image"]:
            P.media_path(out["image"])
    elif kind == "film":
        scenes = []
        for s in (p.get("scenes") or [])[:8]:
            if isinstance(s, dict) and _txt(s.get("prompt")):
                scenes.append({"prompt": _txt(s["prompt"], 900), "narration": _txt(s.get("narration"), 300)})
        out.update(scenes=scenes, title=_txt(p.get("title"), 80) or "film", aspect=aspect, seconds=_num(p.get("seconds"), 2, 8, 5),
                   voice=(p.get("voice") if p.get("voice") in ("femme", "homme", "aucune") or str(p.get("voice")) in ["clone:" + v for v in voice_clone.list_voices()] else "femme"),
                   subtitles=bool(p.get("subtitles", True)), motion=p.get("motion") if p.get("motion") in MOTIONS else "auto",
                   transition=p.get("transition") if p.get("transition") in montage.XFADES else "fade")
        out["prompt"] = out["title"]
        mu = str(p.get("music") or "")
        if mu.startswith("mood:"):
            if mu[5:] in MOODS:
                out["music"] = mu
        elif mu:
            out["music"] = _txt(mu, 200)
            P.media_path(out["music"])
        if not scenes:
            raise ValueError("Ajoutez au moins un plan.")
    else:
        raise ValueError("type de création inconnu")
    if kind in ("image", "video", "edit") and not out["prompt"]:
        raise ValueError("Écrivez d'abord une description.")
    return out


def submit(kind, params, title=""):
    return P.MANAGER.submit(kind, clean_params(kind, params), title)


def status() -> dict:
    s = M.status()
    s.update(voice=tts.available(), voices=voice_clone.list_voices() if voice_clone.available() else [], ffmpeg=bool(config.ffmpeg_path()),
             jobs_active=sum(1 for j in P.MANAGER.jobs.values() if j["status"] in ("en_attente", "en_cours")))
    return s


def public_job(j):
    return {k: j.get(k) for k in ("id", "kind", "title", "status", "message", "percent", "files", "error", "created", "started", "finished")} | \
           {"final_prompt": (j.get("params") or {}).get("final_prompt", "")}


def jobs():
    return [public_job(j) for j in P.MANAGER.list()]


def library(limit=200):
    items = []
    files = [p for p in config.MEDIA_DIR.iterdir() if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".webp", ".mp4")]
    for p in sorted(files, key=lambda x: x.stat().st_mtime, reverse=True)[:limit]:
        items.append({"name": p.name, "url": f"/files/media/{p.name}", "kind": "video" if p.suffix.lower() == ".mp4" else "image", "size": p.stat().st_size})
    return items


def remove(name: str):
    p = P.media_path(Path(name).name)
    if p.parent != config.MEDIA_DIR.resolve():
        raise ValueError("fichier refusé")
    p.unlink()
    return True


def upload(name: str, b64: str) -> str:
    try:
        data = base64.b64decode(b64, validate=False)
    except Exception:
        raise ValueError("fichier illisible")
    if not data or len(data) > config.MAX_UPLOAD_BYTES:
        raise ValueError("image trop grande (15 Mo maximum)")
    ext = next((e for m, e in IMG_MAGIC if data.startswith(m)), None)
    if not ext or (ext == ".webp" and data[8:12] != b"WEBP"):
        raise ValueError("format non pris en charge : utilisez PNG, JPG ou WEBP")
    stem = re.sub(r"[^a-zA-Z0-9_-]+", "-", Path(name).stem)[:30].strip("-") or "image"
    fn = f"{time.strftime('%H%M%S')}-{stem}{ext}"
    (P.UPLOADS / fn).write_bytes(data)
    return "uploads/" + fn


def plan(idea, scenes=4, lang="French"):
    if not _txt(idea):
        raise ValueError("Décrivez d'abord votre idée de film.")
    return storyboard.plan(_txt(idea, 1500), int(_num(scenes, 1, 8, 4)), "French" if lang not in ("English", "Spanish") else lang)


def enhance_text(kind, text):
    if kind not in ("image", "video", "edit"):
        raise ValueError("type inconnu")
    return enhance.enhance(kind, _txt(text))


def can_run(kind: str) -> bool:
    """Vrai si le moteur est installé et que le modèle de ce type de création est téléchargé."""
    if config.LITE:
        return False
    ready = M.status()["ready"]
    return bool(ready["image"] if kind == "image" else ready["video"]) and P.client.alive()


def catalog() -> dict:
    """Styles, préréglages, transitions, ambiances, formats : tout ce que l'interface propose."""
    return {"styles": [{k: s.get(k) for k in ("id", "label", "emoji") if k in s} for s in styles.STYLES],
            "presets": presets.PRESETS, "transitions": list(montage.XFADES), "moods": list(MOODS), "aspects": list(ASPECTS),
            "kb": list(montage.KB_MODES)}


def diagnostic_report():
    try:
        return diagnostic.report()
    except Exception as e:   # le diagnostic ne doit jamais planter : il affiche l'erreur
        return {"ok": False, "checks": [{"name": "Diagnostic", "ok": False, "detail": f"{type(e).__name__} : {e}"}]}


def test_engine():
    try:
        return diagnostic.smoke()
    except Exception as e:
        return {"ok": False, "message": f"{type(e).__name__} : {e}", "seconds": 0}
