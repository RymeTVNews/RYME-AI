"""Les tâches de création : image, retouche, agrandissement, vidéo, film complet."""
import re
import time
import unicodedata
from pathlib import Path
from .. import config, tts, voice_clone
from . import enhance, models as M, montage, music, presets, sizes, storyboard, styles
from .engine import Cancelled, EngineError, NEG_IMAGE, engine, long_side
from .jobs import JobManager

UPLOADS = config.MEDIA_DIR / "uploads"
UPLOADS.mkdir(parents=True, exist_ok=True)
client = engine   # nom conservé : le moteur de création (anciennement ComfyUI)


def slug(text: str, ext: str) -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    t = re.sub(r"[^a-zA-Z0-9]+", "-", t).strip("-").lower()[:40] or "creation"
    return f"{time.strftime('%Y%m%d-%H%M%S')}-{t}.{ext}"


def media_path(name: str) -> Path:
    """Fichier du dossier média (jamais en dehors)."""
    base = config.MEDIA_DIR.resolve()
    p = (base / str(name).lstrip("/\\")).resolve()
    if base != p and base not in p.parents or not p.is_file():
        raise ValueError(f"image introuvable : {name}")
    return p


def _need(feature):
    miss = M.missing(feature)
    if miss:
        raise EngineError("Modèle pas encore téléchargé : " + ", ".join(miss[:3]) + ". Relancez INSTALLER_REPARER.bat (téléchargement automatique).")


def _prog(ctl, label, i=0, n=1):
    """Rappel de progression du moteur -> message + pourcentage de la tâche."""
    def cb(what, frac):
        pre = f"{label} " if label else ""
        ctl.progress(f"{pre}— calcul en cours ({int(frac * 100)} %)", 100 * (i + frac) / n)
    return cb


def _prompt(p, kind, ctl):
    text = (p.get("prompt") or "").strip()
    if not text:
        raise EngineError("La description est vide.")
    if p.get("enhance", True):
        ctl.progress("Rédaction de la description détaillée…")
        text = enhance.enhance(kind, text)
    text, _ = styles.apply_style(text, p.get("style"))
    return text


def _save(ctl, data: bytes, name: str, kind: str):
    (config.MEDIA_DIR / name).write_bytes(data)
    ctl.add_file(name, kind)


def run_image(job, ctl):
    p = job["params"]
    _need("image")
    text = _prompt(p, "image", ctl)
    job["params"]["final_prompt"] = text
    enhance.release_gpu()
    L = long_side(p.get("quality", "standard"))
    w, h = sizes.size_for(p.get("aspect", "1:1"), L, 8)
    n = max(1, min(4, int(p.get("count", 1))))
    for i in range(n):
        if ctl.cancelled():
            raise Cancelled()
        data = client.image(text, w, h, seed=(p.get("seed") + i) if p.get("seed") is not None else None, negative=p.get("negative") or NEG_IMAGE,
                            progress=_prog(ctl, f"Image {i + 1}/{n}", i, n), cancelled=ctl.cancelled, quality=p.get("quality", "standard"))
        if p.get("hd"):
            ctl.progress(f"Image {i + 1}/{n} : amélioration de la netteté (IA)…", 100 * (i + 0.9) / n)
            data = client.upscale(data, 2)
        _save(ctl, data, slug(p["prompt"], "png"), "image")


def run_edit(job, ctl):
    p = job["params"]
    _need("edit")
    text = _prompt(p, "edit", ctl)
    enhance.release_gpu()
    src = media_path(p.get("image", "")).read_bytes()
    data = client.edit(text, src, p.get("seed"), strength=float(p.get("strength", 0.6)), progress=_prog(ctl, "Retouche"), cancelled=ctl.cancelled)
    if p.get("hd"):
        ctl.progress("Amélioration de la netteté (IA)…", 90)
        data = client.upscale(data, 2)
    _save(ctl, data, slug("retouche-" + p.get("prompt", ""), "png"), "image")


def run_upscale(job, ctl):
    p = job["params"]
    ctl.progress("Agrandissement…", 30)
    data = client.upscale(media_path(p.get("image", "")).read_bytes(), int(p.get("factor", 2)))
    _save(ctl, data, slug("agrandi", "png"), "image")


def animate(png: Path, aspect, seconds, i, out: Path, mode=None):
    """Image fixe -> petit film (zoom ou panoramique lent, différent d'un plan à l'autre)."""
    montage.ken_burns(png, out, seconds, sizes.size_for(aspect, 1280, 2), 24, mode or montage.KB_MODES[i % len(montage.KB_MODES)])


def run_video(job, ctl):
    p = job["params"]
    mode = p.get("motion", "auto")
    ia = (mode == "ia" or (mode == "auto" and M.video_mode() in ("wan", "ia"))) and not p.get("image")
    cap = 5 if M.video_mode() == "wan" else 3
    seconds = max(2, min(cap if ia else 10, float(p.get("seconds", cap if ia else 5))))
    text = _prompt(p, "video", ctl)
    job["params"]["final_prompt"] = text
    enhance.release_gpu()
    name = slug(p["prompt"], "mp4")
    if ia:   # vraie animation par IA (Wan 2.1, ou AnimateDiff)
        _need("video")
        data = client.video(text, p.get("aspect", "16:9"), seconds, p.get("seed"), progress=_prog(ctl, "Vidéo"), cancelled=ctl.cancelled)
        _save(ctl, data, name, "video")
        if p.get("grade"):
            ctl.progress("Finition cinéma…", 97)
            montage.finish(config.MEDIA_DIR / name)
        return
    # image animée (zoom / panoramique) : à partir de votre image, ou d'une image créée d'après la description
    if p.get("image"):
        src = media_path(p["image"])
    else:
        _need("image")
        w, h = sizes.size_for(p.get("aspect", "16:9"), long_side(still=True), 8)
        data = client.image(text, w, h, seed=p.get("seed"), progress=_prog(ctl, "Image de départ", 0, 2), cancelled=ctl.cancelled)
        src = UPLOADS / slug("depart", "png")
        src.write_bytes(data)
    ctl.progress("Animation de l'image…", 90)
    animate(src, p.get("aspect", "16:9"), seconds, 0, config.MEDIA_DIR / name, p.get("kb") if p.get("kb") in montage.KB_MODES else None)
    if p.get("grade"):
        ctl.progress("Finition cinéma…", 97)
        montage.finish(config.MEDIA_DIR / name)
    ctl.add_file(name, "video")


def run_film(job, ctl):
    """Film complet : plans -> images (ou clips IA) -> voix off -> montage."""
    p = job["params"]
    scenes = p.get("scenes") or []
    if not scenes:
        raise EngineError("Le scénario est vide.")
    ia = p.get("motion") == "ia" and M.video_ready()
    _need("video" if ia else "image")
    enhance.release_gpu()
    aspect = p.get("aspect", "16:9")
    seconds = (4.0 if M.video_mode() == "wan" else 3.0) if ia else max(2, min(8, float(p.get("seconds", 5))))
    voice = p.get("voice", "femme")
    cloned = voice.startswith("clone:")
    use_voice = cloned or (voice in ("femme", "homme") and tts.available())
    work = config.MEDIA_DIR / f"film-{job['id']}"
    work.mkdir(exist_ok=True)
    seed = p.get("seed")
    n = len(scenes)
    parts, notes = [], []
    style = p.get("style")
    if cloned:   # toutes les voix d'un coup, avant les images (un seul chargement du modèle de voix)
        ctl.progress("Voix clonée : enregistrement de la narration…", 1)
        try:
            voice_clone.synthesize_many([(sc.get("narration", ""), work / f"s{i}.wav") for i, sc in enumerate(scenes) if sc.get("narration")], voice[6:])
        except voice_clone.VoiceCloneError as e:
            notes.append(str(e))
            use_voice = False
    w, h = sizes.size_for(aspect, long_side(still=True), 8)
    for i, sc in enumerate(scenes):   # 1) toutes les images (ou tous les clips) d'une seule passe : un seul chargement de modèle
        if ctl.cancelled():
            raise Cancelled()
        sd = int(seed) + i if seed not in (None, "", -1) else None
        text, _ = styles.apply_style(sc["prompt"], style)
        if ia:
            data = client.video(text, aspect, seconds, sd, progress=_prog(ctl, f"Plan {i + 1}/{n} : clip", i, n), cancelled=ctl.cancelled)
            (work / f"s{i}.mp4").write_bytes(data)
        else:
            data = client.image(text, w, h, seed=sd, progress=_prog(ctl, f"Plan {i + 1}/{n} : image", i, n), cancelled=ctl.cancelled)
            (work / f"s{i}.png").write_bytes(data)
    for i, sc in enumerate(scenes):   # 2) animation, voix
        if not ia:
            ctl.progress(f"Plan {i + 1}/{n} : animation", 70 + 20 * i / n)
            animate(work / f"s{i}.png", aspect, seconds, i, work / f"s{i}.mp4")
        audio = None
        if use_voice and sc.get("narration"):
            try:
                if not cloned:
                    tts.synthesize(sc["narration"], work / f"s{i}.wav", voice)
                audio = work / f"s{i}.wav"
            except tts.TtsError as e:
                notes.append(str(e))
                use_voice = False
        parts.append({"video": work / f"s{i}.mp4", "audio": audio, "text": sc.get("narration") or None})
    ctl.progress("Montage final…", 95)
    W_, H_ = sizes.size_for(aspect, 1280, 2)
    name = slug(p.get("title") or "film", "mp4")
    music_file = None
    if p.get("music") and str(p["music"]).startswith("mood:"):   # musique de fond générée par RYME AI
        music_file = work / "musique.wav"
        music_file.write_bytes(music.generate_music(90.0, str(p["music"])[5:]))
    elif p.get("music"):
        music_file = media_path(p["music"])
    montage.assemble(parts, config.MEDIA_DIR / name, size=(W_, H_), fps=24, subtitles=bool(p.get("subtitles", True)),
                     music=str(music_file) if music_file else None, xfade=p.get("transition", "fade"))
    if p.get("grade"):
        ctl.progress("Finition cinéma…", 99)
        montage.finish(config.MEDIA_DIR / name)
    ctl.add_file(name, "video")
    if notes:
        ctl.progress("Terminé (sans voix : " + notes[0] + ")")


def run_video_enhance(job, ctl):
    """Améliore une vidéo de la bibliothèque : Real-ESRGAN image par image (×2), 30 images/s, son conservé."""
    p = job["params"]
    src = media_path(p.get("video", ""))
    if src.suffix.lower() != ".mp4":
        raise EngineError("Choisissez une vidéo (.mp4).")
    enhance.release_gpu()
    data = client.video_upscale(src, progress=_prog(ctl, "Amélioration de la vidéo"), cancelled=ctl.cancelled)
    name = slug("hd-" + src.stem, "mp4")
    (config.MEDIA_DIR / name).write_bytes(data)
    if p.get("grade"):
        ctl.progress("Finition cinéma…", 98)
        montage.finish(config.MEDIA_DIR / name)
    ctl.add_file(name, "video")


RUNNERS = {"image": run_image, "edit": run_edit, "upscale": run_upscale, "video": run_video, "film": run_film, "video_enhance": run_video_enhance}
MANAGER = JobManager(RUNNERS)
