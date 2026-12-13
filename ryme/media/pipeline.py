"""Les tâches de création : image, retouche, agrandissement, vidéo, film complet."""
import re
import time
import unicodedata
from pathlib import Path
from .. import config, tts, voice_clone
from . import enhance, models as M, montage, storyboard, workflows as W
from .comfy_client import ComfyClient, ComfyError, Cancelled
from .jobs import JobManager

UPLOADS = config.MEDIA_DIR / "uploads"
UPLOADS.mkdir(parents=True, exist_ok=True)
client = ComfyClient()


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
        raise ComfyError("Modèles manquants : " + ", ".join(Path(x).name for x in miss[:4]) +
                         (" …" if len(miss) > 4 else "") + ". Relancez INSTALLER_RYME_AI.bat pour les télécharger.")


def _ready(ctl, feature):
    if not client.alive():
        raise ComfyError("ComfyUI ne répond pas. Fermez RYME AI puis relancez-le avec LANCER_RYME_AI.bat.")
    _need(feature)


def _tick(ctl, label, step=0, steps=1):
    def cb(state, pos, elapsed):
        if state == "pending":
            ctl.progress(f"{label} — en attente ({pos} avant)")
        else:
            m, s = divmod(int(elapsed), 60)
            ctl.progress(f"{label} — calcul en cours ({m} min {s:02d} s)" if m else f"{label} — calcul en cours ({s} s)",
                         100 * step / steps)
    return cb


def _prompt(p, kind, ctl):
    text = (p.get("prompt") or "").strip()
    if not text:
        raise ComfyError("La description est vide.")
    if p.get("enhance", True):
        ctl.progress("Rédaction de la description détaillée…")
        text = enhance.enhance(kind, text)
    return text


def _upload(name, ctl):
    p = media_path(name)
    return client.upload_image(p.read_bytes(), p.name)


def _save(ctl, data: bytes, name: str, kind: str):
    (config.MEDIA_DIR / name).write_bytes(data)
    ctl.add_file(name, kind)


def run_image(job, ctl):
    p = job["params"]
    _ready(ctl, M.image_feature())
    text = _prompt(p, "image", ctl)
    job["params"]["final_prompt"] = text
    enhance.release_gpu()
    long_side = {"rapide": 768, "standard": 1024, "haute": 1536}.get(p.get("quality", "standard"), 1024)
    w, h = W.size_for(p.get("aspect", "1:1"), long_side, 16)
    n = max(1, min(4, int(p.get("count", 1))))
    for i in range(n):
        wf, out = W.image(text, w, h, seed=p.get("seed") if n == 1 else None)
        for fn, data in client.run(wf, out, _tick(ctl, f"Image {i + 1}/{n}", i, n), ctl.cancelled):
            _save(ctl, data, slug(p["prompt"], "png"), "image")


def run_edit(job, ctl):
    p = job["params"]
    _ready(ctl, M.edit_feature())
    text = _prompt(p, "edit", ctl)
    enhance.release_gpu()
    img = _upload(p.get("image", ""), ctl)
    wf, out = W.edit_image(text, img, p.get("seed"))
    for fn, data in client.run(wf, out, _tick(ctl, "Retouche"), ctl.cancelled):
        _save(ctl, data, slug("retouche-" + p.get("prompt", ""), "png"), "image")


def run_upscale(job, ctl):
    p = job["params"]
    _ready(ctl, "upscale")
    img = _upload(p.get("image", ""), ctl)
    wf, out = W.upscale(img)
    for fn, data in client.run(wf, out, _tick(ctl, "Agrandissement"), ctl.cancelled):
        _save(ctl, data, slug("agrandi", "png"), "image")


def _tier(p):
    """'pro', 'standard' ou 'images' (édition Compact : images animées, sans modèle vidéo)."""
    if p.get("tier") == "images":
        return "images"
    return M.video_mode()


def _ready_video(ctl, tier):
    _ready(ctl, M.image_feature() if tier == "images" else W.feature_for_video(tier))


def animate(png: Path, aspect, seconds, i, out: Path):
    """Image fixe -> petit film (zoom ou panoramique lent, différent d'un plan à l'autre)."""
    montage.ken_burns(png, out, seconds, W.size_for(aspect, 1280, 2), 24, montage.KB_MODES[i % len(montage.KB_MODES)])


def make_clip(prompt, aspect, seconds, seed, image_file, tier, ctl, label, step=0, steps=1):
    """Une vidéo ; renvoie les octets du MP4."""
    wf, out = W.video(prompt, aspect, seconds, seed, image_file, tier)
    return client.run(wf, out, _tick(ctl, label, step, steps), ctl.cancelled)[0][1]


def run_video(job, ctl):
    p = job["params"]
    tier = _tier(p)
    _ready_video(ctl, tier)
    seconds = max(2, min(10 if tier != "pro" else 8, float(p.get("seconds", 5))))
    text = _prompt(p, "video", ctl)
    job["params"]["final_prompt"] = text
    enhance.release_gpu()
    if tier == "images":   # édition Compact : une image puis une animation (zoom / panoramique)
        if p.get("image"):
            src = media_path(p["image"])
        else:
            w, h = W.size_for(p.get("aspect", "16:9"), 1280, 16)
            wf, out = W.image(text, w, h, seed=p.get("seed"))
            data = client.run(wf, out, _tick(ctl, "Image", 0, 2), ctl.cancelled)[0][1]
            src = UPLOADS / slug("depart", "png")
            src.write_bytes(data)
        name = slug(p["prompt"], "mp4")
        ctl.progress("Animation de l'image…", 90)
        animate(src, p.get("aspect", "16:9"), seconds, 0, config.MEDIA_DIR / name)
        ctl.add_file(name, "video")
        return
    img_file = _upload(p["image"], ctl) if p.get("image") else None
    steps = 1
    if not img_file and p.get("image_first"):   # image d'abord (plus fidèle), puis animation
        _ready(ctl, M.image_feature())
        steps = 2
        w, h = W.size_for(p.get("aspect", "16:9"), 1280, 16)
        wf, out = W.image(text, w, h)
        data = client.run(wf, out, _tick(ctl, "Image de départ", 0, 2), ctl.cancelled)[0][1]
        nm = slug("depart", "png")
        (UPLOADS / nm).write_bytes(data)
        img_file = client.upload_image(data, nm)
    data = make_clip(text, p.get("aspect", "16:9"), seconds, p.get("seed"), img_file, tier, ctl, "Vidéo", steps - 1, steps)
    _save(ctl, data, slug(p["prompt"], "mp4"), "video")


def run_film(job, ctl):
    """Film complet : plans -> image -> vidéo -> voix off -> montage."""
    p = job["params"]
    tier = _tier(p)
    scenes = p.get("scenes") or []
    if not scenes:
        raise ComfyError("Le scénario est vide.")
    _ready(ctl, M.image_feature())
    _ready_video(ctl, tier)
    enhance.release_gpu()
    aspect = p.get("aspect", "16:9")
    seconds = max(2, min(8, float(p.get("seconds", 5))))
    voice = p.get("voice", "femme")
    cloned = voice.startswith("clone:")
    use_voice = cloned or (voice in ("femme", "homme") and tts.available())
    work = config.MEDIA_DIR / f"film-{job['id']}"
    work.mkdir(exist_ok=True)
    seed = p.get("seed")
    n = len(scenes)
    parts, notes = [], []
    if cloned:   # toutes les voix d'un coup, avant les images (un seul chargement du modèle de voix)
        ctl.progress("Voix clonée : enregistrement de la narration…", 1)
        try:
            voice_clone.synthesize_many([(sc.get("narration", ""), work / f"s{i}.wav") for i, sc in enumerate(scenes) if sc.get("narration")], voice[6:])
        except voice_clone.VoiceCloneError as e:
            notes.append(str(e))
            use_voice = False
    for i, sc in enumerate(scenes):
        base = 100 * i / n
        ctl.progress(f"Plan {i + 1}/{n} : image", base)
        w, h = W.size_for(aspect, 1280, 16)
        wf, out = W.image(sc["prompt"], w, h, seed=(int(seed) + i if seed not in (None, "", -1) else None))
        img = client.run(wf, out, _tick(ctl, f"Plan {i + 1}/{n} : image", i, n), ctl.cancelled)[0][1]
        (work / f"s{i}.png").write_bytes(img)
        if config.vram_gb() and config.vram_gb() < 16:
            client.free()
        if tier == "images":
            ctl.progress(f"Plan {i + 1}/{n} : animation de l'image", base + 50 / n)
            animate(work / f"s{i}.png", aspect, seconds, i, work / f"s{i}.mp4")
        else:
            up = client.upload_image(img, f"{job['id']}_s{i}.png")
            clip = make_clip(sc["prompt"], aspect, seconds, seed, up, tier, ctl, f"Plan {i + 1}/{n} : vidéo", i, n)
            (work / f"s{i}.mp4").write_bytes(clip)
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
    long_side = 1280
    W_, H_ = W.size_for(aspect, long_side, 2)
    name = slug(p.get("title") or "film", "mp4")
    r = montage.assemble(parts, config.MEDIA_DIR / name, size=(W_, H_), fps=24, subtitles=bool(p.get("subtitles", True)),
                         music=p.get("music") and str(media_path(p["music"])) or None)
    ctl.add_file(name, "video")
    if notes:
        ctl.progress("Terminé (sans voix : " + notes[0] + ")")


RUNNERS = {"image": run_image, "edit": run_edit, "upscale": run_upscale, "video": run_video, "film": run_film}
MANAGER = JobManager(RUNNERS)
MANAGER.on_cancel_running = client.interrupt
