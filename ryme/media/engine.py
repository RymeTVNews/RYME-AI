"""Moteur de création d'images et de vidéos 100 % Python (PyTorch + diffusers), à la place de ComfyUI :
pas de serveur séparé, pas de fenêtre en plus, une seule installation.

Images : SDXL-Turbo (4 étapes, très rapide) par défaut, ou tout modèle Stable Diffusion via RYME_IMAGE_MODEL.
Vidéos : AnimateDiff (Stable Diffusion 1.5 + module de mouvement).
Une seule famille de modèles reste en mémoire à la fois (16 Go de RAM)."""
import gc
import io
import logging
import os
import subprocess
import tempfile
import threading
from pathlib import Path
from .. import config
from . import hardware, sizes

log = logging.getLogger("ryme.engine")

IMAGE_MODEL = os.getenv("RYME_IMAGE_MODEL", "stabilityai/sdxl-turbo")
VIDEO_BASE = os.getenv("RYME_VIDEO_BASE", "stable-diffusion-v1-5/stable-diffusion-v1-5")
VIDEO_MOTION = os.getenv("RYME_VIDEO_MOTION", "guoyww/animatediff-motion-adapter-v1-5-2")
NEG_IMAGE = "blurry, low quality, deformed, extra fingers, bad anatomy, watermark, text, jpeg artifacts"
PATTERNS = ["*.json", "*.txt", "*.model", "*.fp16.safetensors"]   # fichiers utiles seulement (pas les copies fp32)


class EngineError(RuntimeError):
    """Erreur de création, avec un message en français destiné à l'utilisateur."""


class Cancelled(Exception):
    pass


def is_turbo(model=None) -> bool:
    return "turbo" in (model or IMAGE_MODEL).lower()


def has_libs() -> bool:
    import importlib.util as u
    return bool(u.find_spec("torch") and u.find_spec("diffusers"))


def cuda_ok() -> bool:
    try:
        import torch
        return bool(torch.cuda.is_available())
    except Exception:
        return False


def cached(repo: str) -> bool:
    """Le modèle est-il déjà téléchargé (cache Hugging Face de RYME AI) ?"""
    d = config.MODEL_DIR / "hub" / ("models--" + repo.replace("/", "--")) / "snapshots"
    return d.is_dir() and any(d.iterdir())


def long_side(quality="standard", still=False) -> int:
    if is_turbo() or "v1-5" in IMAGE_MODEL:
        return 768 if still else {"rapide": 512, "standard": 640, "haute": 768}.get(quality, 640)
    return 1024 if still else {"rapide": 768, "standard": 1024, "haute": 1280}.get(quality, 1024)


def download(repo: str, patterns=None, log_fn=print):
    """Télécharge un modèle (reprise automatique) dans le dossier de RYME AI."""
    from huggingface_hub import snapshot_download
    log_fn(f"Téléchargement de {repo} …")
    snapshot_download(repo, cache_dir=str(config.MODEL_DIR / "hub"), allow_patterns=patterns or PATTERNS)


def _tcheck(cancelled):
    if cancelled and cancelled():
        raise Cancelled()


class Engine:
    def __init__(self):
        self._lock = threading.RLock()
        self._txt = None
        self._img = None
        self._anim = None

    # ---- état
    def alive(self) -> bool:
        return has_libs()

    def device(self) -> str:
        return "cuda" if cuda_ok() else "cpu"

    def _env(self):
        os.environ.setdefault("HF_HOME", str(config.MODEL_DIR))
        os.environ.setdefault("HF_HUB_CACHE", str(config.MODEL_DIR / "hub"))
        os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

    def _torch(self):
        if not has_libs():
            raise EngineError("PyTorch / diffusers ne sont pas installés. Relancez INSTALLER_RYME_AI.bat (ou INSTALLER_REPARER.bat).")
        import torch
        return torch

    def unload(self):
        with self._lock:
            self._txt = self._img = self._anim = None
            hardware.free_gpu()

    def _place(self, pipe):
        torch = self._torch()
        pipe.set_progress_bar_config(disable=True)
        if self.device() == "cuda":
            if hardware.profile()["offload"]:
                pipe.enable_model_cpu_offload()
            else:
                pipe.to("cuda")
        return pipe

    def _dtype(self):
        torch = self._torch()
        return torch.float16 if self.device() == "cuda" else torch.float32

    def _from(self, cls, repo, **kw):
        self._env()
        dtype = self._dtype()
        try:
            return cls.from_pretrained(repo, torch_dtype=dtype, variant="fp16" if str(dtype).endswith("float16") else None,
                                       cache_dir=str(config.MODEL_DIR / "hub"), **kw)
        except (OSError, ValueError):
            return cls.from_pretrained(repo, torch_dtype=dtype, cache_dir=str(config.MODEL_DIR / "hub"), **kw)

    # ---- chargement
    def _text2img(self):
        if self._txt is None:
            self._anim = None
            hardware.free_gpu()
            from diffusers import AutoPipelineForText2Image
            try:
                self._txt = self._place(self._from(AutoPipelineForText2Image, IMAGE_MODEL, safety_checker=None, requires_safety_checker=False))
            except (OSError, ValueError, ImportError) as e:
                raise EngineError(self._load_error(IMAGE_MODEL, e)) from e
        return self._txt

    def _img2img(self):
        if self._img is None:
            from diffusers import AutoPipelineForImage2Image
            self._img = AutoPipelineForImage2Image.from_pipe(self._text2img())
        return self._img

    def _animate(self):
        if self._anim is None:
            self._txt = self._img = None
            hardware.free_gpu()
            from diffusers import AnimateDiffPipeline, DDIMScheduler, MotionAdapter
            try:
                self._env()
                dtype = self._dtype()
                adapter = MotionAdapter.from_pretrained(VIDEO_MOTION, torch_dtype=dtype, cache_dir=str(config.MODEL_DIR / "hub"))
                pipe = self._from(AnimateDiffPipeline, VIDEO_BASE, motion_adapter=adapter)
                pipe.scheduler = DDIMScheduler.from_pretrained(VIDEO_BASE, subfolder="scheduler", clip_sample=False, timestep_spacing="linspace",
                                                               beta_schedule="linear", steps_offset=1, cache_dir=str(config.MODEL_DIR / "hub"))
                pipe.vae.enable_slicing()
                self._anim = self._place(pipe)
            except (OSError, ValueError, ImportError) as e:
                raise EngineError(self._load_error(VIDEO_BASE, e)) from e
        return self._anim

    @staticmethod
    def _load_error(repo, e):
        return (f"Impossible de charger le modèle « {repo} » : {str(e)[:200]}. Vérifiez la connexion internet (premier téléchargement) "
                "et l'espace disque, puis relancez INSTALLER_REPARER.bat.")

    # ---- appels communs
    def _call(self, pipe, label, steps, progress, cancelled, **kw):
        import inspect
        torch = self._torch()
        params = inspect.signature(pipe.__call__).parameters
        if "callback_on_step_end" in params:
            def cb(p, step, t, ck):
                _tcheck(cancelled)
                if progress:
                    progress(label, min(1.0, (step + 1) / steps))
                return ck
            kw["callback_on_step_end"] = cb
        try:
            return pipe(**kw)
        except RuntimeError as e:
            if "out of memory" in str(e).lower():
                hardware.free_gpu()
                raise EngineError("Mémoire de la carte graphique saturée. Fermez les autres programmes (jeux, navigateur) "
                                  "ou choisissez une qualité plus basse, puis réessayez.") from e
            raise EngineError("La création a échoué : " + str(e)[:200]) from e

    @staticmethod
    def _png(img) -> bytes:
        b = io.BytesIO()
        img.save(b, "PNG")
        return b.getvalue()

    # ---- images
    def image(self, prompt, width, height, seed=None, negative=NEG_IMAGE, steps=None, progress=None, cancelled=None, quality="standard") -> bytes:
        with self._lock:
            torch = self._torch()
            pipe = self._text2img()
            turbo = is_turbo()
            n = steps or ((4 if quality != "haute" else 6) if turbo else {"rapide": 15, "standard": 25, "haute": 35}.get(quality, 25))
            gen = torch.Generator(device="cpu").manual_seed(int(seed) if seed not in (None, "", -1) else int.from_bytes(os.urandom(4), "little"))
            kw = dict(prompt=prompt, width=width, height=height, num_inference_steps=n, generator=gen,
                      guidance_scale=0.0 if turbo else 7.0)
            if not turbo:
                kw["negative_prompt"] = negative
            out = self._call(pipe, "Image", n, progress, cancelled, **kw)
            hardware.free_gpu()
            return self._png(out.images[0])

    def edit(self, prompt, png: bytes, seed=None, strength=0.6, progress=None, cancelled=None, negative=NEG_IMAGE) -> bytes:
        from PIL import Image
        with self._lock:
            torch = self._torch()
            src = Image.open(io.BytesIO(png)).convert("RGB")
            w, h = src.size
            k = min(1.0, 768 / max(w, h))
            src = src.resize((max(256, int(w * k) // 8 * 8), max(256, int(h * k) // 8 * 8)), Image.LANCZOS)
            pipe = self._img2img()
            turbo = is_turbo()
            n = 8 if turbo else 30
            gen = torch.Generator(device="cpu").manual_seed(int(seed) if seed not in (None, "", -1) else int.from_bytes(os.urandom(4), "little"))
            kw = dict(prompt=prompt, image=src, strength=strength, num_inference_steps=n, generator=gen, guidance_scale=0.0 if turbo else 7.0)
            if not turbo:
                kw["negative_prompt"] = negative
            out = self._call(pipe, "Retouche", max(1, int(n * strength)), progress, cancelled, **kw)
            hardware.free_gpu()
            return self._png(out.images[0])

    @staticmethod
    def upscale(png: bytes, factor=2) -> bytes:
        """Agrandit ×2 (Lanczos + netteté) : rapide, sans modèle supplémentaire."""
        from PIL import Image, ImageFilter
        img = Image.open(io.BytesIO(png)).convert("RGB")
        k = min(factor, 4096 / max(img.size))
        img = img.resize((int(img.width * k), int(img.height * k)), Image.LANCZOS).filter(ImageFilter.UnsharpMask(radius=2, percent=70, threshold=2))
        b = io.BytesIO()
        img.save(b, "PNG")
        return b.getvalue()

    # ---- vidéo
    def video(self, prompt, aspect="16:9", seconds=3, seed=None, negative=NEG_IMAGE, steps=20, progress=None, cancelled=None) -> bytes:
        """Clip animé par IA (AnimateDiff, 8 images/s, interpolé à 24 images/s). Durée utile : 2 à 3 secondes."""
        with self._lock:
            torch = self._torch()
            fps_in = 8
            w, h = sizes.size_for(aspect, 768, 8)
            frames, h, w = hardware.clamp_video(int(round(seconds * fps_in)), h, w)
            pipe = self._animate()
            gen = torch.Generator(device="cpu").manual_seed(int(seed) if seed not in (None, "", -1) else int.from_bytes(os.urandom(4), "little"))
            kw = dict(prompt=prompt, negative_prompt=negative, num_frames=frames, num_inference_steps=steps, height=h, width=w,
                      generator=gen, guidance_scale=7.5, output_type="pil")
            try:
                out = self._call(pipe, "Vidéo", steps, progress, cancelled, **kw)
            except EngineError as e:
                if "saturée" in str(e) and not hardware.profile()["offload"]:
                    pipe.enable_model_cpu_offload()   # on réessaie une fois en mode économe
                    out = self._call(pipe, "Vidéo", steps, progress, cancelled, **kw)
                else:
                    raise
            imgs = out.frames[0]
            hardware.free_gpu()
            return encode_frames(imgs, fps_in)


def encode_frames(imgs, fps_in=8, fps_out=24) -> bytes:
    """Images PIL -> MP4 (24 images/s, interpolation de mouvement si ffmpeg la propose)."""
    ff = config.ffmpeg_path()
    if not ff:
        raise EngineError("FFmpeg est introuvable : relancez INSTALLER_RYME_AI.bat.")
    with tempfile.TemporaryDirectory() as tmp:
        for i, im in enumerate(imgs):
            im.convert("RGB").save(Path(tmp) / f"f{i:04d}.png")
        out = Path(tmp) / "o.mp4"
        base = [ff, "-y", "-hide_banner", "-loglevel", "error", "-framerate", str(fps_in), "-i", str(Path(tmp) / "f%04d.png")]
        enc = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
        last = ""
        for vf in (f"minterpolate=fps={fps_out}:mi_mode=mci:mc_mode=aobmc:vsbmc=1,scale=trunc(iw/2)*2:trunc(ih/2)*2",
                   f"fps={fps_out},scale=trunc(iw/2)*2:trunc(ih/2)*2"):
            r = subprocess.run(base + ["-vf", vf] + enc + [str(out)], capture_output=True, text=True, timeout=600)
            if r.returncode == 0 and out.is_file():
                return out.read_bytes()
            last = r.stderr[-200:]
        raise EngineError("Assemblage de la vidéo impossible : " + last)


engine = Engine()
