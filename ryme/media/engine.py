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

IMAGE_MODEL = os.getenv("RYME_IMAGE_MODEL", "stabilityai/sdxl-turbo")   # rapide (4 étapes)
IMAGE_HQ = os.getenv("RYME_IMAGE_HQ", "stabilityai/stable-diffusion-xl-base-1.0")   # qualité standard / haute (30 à 40 étapes)
VIDEO_WAN = os.getenv("RYME_VIDEO_WAN", "Wan-AI/Wan2.1-T2V-1.3B-Diffusers")   # vidéo IA de bonne qualité (480p, 16 images/s)
VIDEO_BASE = os.getenv("RYME_VIDEO_BASE", "stable-diffusion-v1-5/stable-diffusion-v1-5")
VIDEO_MOTION = os.getenv("RYME_VIDEO_MOTION", "guoyww/animatediff-motion-adapter-v1-5-2")
NEG_IMAGE = "blurry, low quality, deformed, extra fingers, bad anatomy, watermark, text, jpeg artifacts"
PATTERNS = ["*.json", "*.txt", "*.model", "*.fp16.safetensors"]   # fichiers utiles seulement (pas les copies fp32)
PATTERNS_ALL = ["*.json", "*.txt", "*.model", "*.safetensors"]   # dépôts sans variante fp16 (Wan)
ESRGAN_URL = "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth"
ESRGAN_FILE = config.MODEL_DIR / "esrgan" / "RealESRGAN_x4plus.pth"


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


def pick_image_model(quality="standard") -> str:
    """Modèle d'images selon la qualité demandée (et ce qui est téléchargé)."""
    order = [IMAGE_MODEL, IMAGE_HQ] if quality == "rapide" else [IMAGE_HQ, IMAGE_MODEL]
    for r in order:
        if cached(r):
            return r
    return order[0]


def long_side(quality="standard", still=False) -> int:
    repo = pick_image_model(quality)
    if is_turbo(repo) or "v1-5" in repo:
        return 768 if still else {"rapide": 512, "standard": 640, "haute": 768}.get(quality, 640)
    return 1024 if still else {"rapide": 768, "standard": 1024, "haute": 1024}.get(quality, 1024)


def esrgan_ready() -> bool:
    import importlib.util as u
    return ESRGAN_FILE.is_file() and bool(u.find_spec("spandrel"))


def download_file(url: str, dest: Path, log_fn=print):
    """Télécharge un fichier seul (reprise impossible : petit fichier)."""
    import urllib.request
    dest.parent.mkdir(parents=True, exist_ok=True)
    log_fn(f"Téléchargement de {dest.name} …")
    tmp = dest.with_suffix(dest.suffix + ".part")
    urllib.request.urlretrieve(url, tmp)
    tmp.replace(dest)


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
        self._txt_repo = None
        self._img = None
        self._anim = None
        self._wan = None
        self._esr = None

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
            self._txt = self._img = self._anim = self._wan = self._esr = None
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
    def _text2img(self, repo=None):
        repo = repo or IMAGE_MODEL
        if self._txt is None or self._txt_repo != repo:
            self._txt = self._img = self._anim = self._wan = None
            hardware.free_gpu()
            from diffusers import AutoPipelineForText2Image
            try:
                self._txt = self._place(self._from(AutoPipelineForText2Image, repo, safety_checker=None, requires_safety_checker=False))
                self._txt_repo = repo
            except (OSError, ValueError, ImportError) as e:
                raise EngineError(self._load_error(repo, e)) from e
        return self._txt

    def _img2img(self):
        if self._img is None:
            from diffusers import AutoPipelineForImage2Image
            self._img = AutoPipelineForImage2Image.from_pipe(self._text2img(self._txt_repo or pick_image_model("standard")))
        return self._img

    def _animate(self):
        if self._anim is None:
            self._txt = self._img = self._wan = None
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

    def _wan_pipe(self):
        """Wan 2.1 (1,3 milliard de paramètres) : bien meilleur qu'AnimateDiff. Toujours en mode économe (~11 Go de VRAM)."""
        if self._wan is None:
            self._txt = self._img = self._anim = None
            hardware.free_gpu()
            torch = self._torch()
            try:
                self._env()
                from diffusers import AutoencoderKLWan, UniPCMultistepScheduler, WanPipeline
                cache = str(config.MODEL_DIR / "hub")
                vae = AutoencoderKLWan.from_pretrained(VIDEO_WAN, subfolder="vae", torch_dtype=torch.float32, cache_dir=cache)
                pipe = WanPipeline.from_pretrained(VIDEO_WAN, vae=vae, torch_dtype=torch.bfloat16 if self.device() == "cuda" else torch.float32, cache_dir=cache)
                pipe.scheduler = UniPCMultistepScheduler.from_config(pipe.scheduler.config, flow_shift=3.0)
                pipe.set_progress_bar_config(disable=True)
                if self.device() == "cuda":
                    pipe.enable_model_cpu_offload()
                self._wan = pipe
            except (OSError, ValueError, ImportError) as e:
                raise EngineError(self._load_error(VIDEO_WAN, e)) from e
        return self._wan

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
            repo = pick_image_model(quality)
            pipe = self._text2img(repo)
            turbo = is_turbo(repo)
            n = steps or ((4 if quality != "haute" else 6) if turbo else {"rapide": 20, "standard": 30, "haute": 40}.get(quality, 30))
            gen = torch.Generator(device="cpu").manual_seed(int(seed) if seed not in (None, "", -1) else int.from_bytes(os.urandom(4), "little"))
            kw = dict(prompt=prompt, width=width, height=height, num_inference_steps=n, generator=gen,
                      guidance_scale=0.0 if turbo else 6.5)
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
            turbo = is_turbo(self._txt_repo or pick_image_model("standard"))
            n = 8 if turbo else 32
            gen = torch.Generator(device="cpu").manual_seed(int(seed) if seed not in (None, "", -1) else int.from_bytes(os.urandom(4), "little"))
            kw = dict(prompt=prompt, image=src, strength=strength, num_inference_steps=n, generator=gen, guidance_scale=0.0 if turbo else 7.0)
            if not turbo:
                kw["negative_prompt"] = negative
            out = self._call(pipe, "Retouche", max(1, int(n * strength)), progress, cancelled, **kw)
            hardware.free_gpu()
            return self._png(out.images[0])

    def _esrgan(self):
        """Real-ESRGAN (agrandissement par IA) ; None s'il n'est pas installé."""
        if self._esr is None:
            if not esrgan_ready() or not has_libs():
                return None
            try:
                from spandrel import ModelLoader
                torch = self._torch()
                m = ModelLoader().load_from_file(str(ESRGAN_FILE))
                m.eval()
                if self.device() == "cuda":
                    m.cuda()
                    if getattr(m, "supports_half", False):
                        m.half()
                self._esr = m
            except Exception as e:   # modèle abîmé, spandrel absent...
                log.warning("Real-ESRGAN indisponible : %s", e)
                return None
        return self._esr

    def _esr_run(self, model, img, tile=256, pad=16):
        """Passe l'image PIL dans Real-ESRGAN par morceaux (économise la VRAM). Renvoie l'image agrandie (×4)."""
        import numpy as np
        from PIL import Image
        torch = self._torch()
        arr = np.asarray(img.convert("RGB"))
        H, W = arr.shape[:2]
        s = int(getattr(model, "scale", 4))
        dev = "cuda" if self.device() == "cuda" else "cpu"
        half = dev == "cuda" and getattr(model, "supports_half", False)
        out = np.zeros((H * s, W * s, 3), np.uint8)
        for y in range(0, H, tile):
            for x in range(0, W, tile):
                y0, x0, y1, x1 = max(0, y - pad), max(0, x - pad), min(H, y + tile + pad), min(W, x + tile + pad)
                t = torch.from_numpy(arr[y0:y1, x0:x1]).permute(2, 0, 1)[None].float().div(255).to(dev)
                if half:
                    t = t.half()
                with torch.no_grad():
                    r = model(t)
                r = r.clamp(0, 1)[0].permute(1, 2, 0).float().cpu().numpy()
                r = (r * 255).round().astype(np.uint8)
                oy, ox = (y - y0) * s, (x - x0) * s
                h2, w2 = min(tile, H - y) * s, min(tile, W - x) * s
                out[y * s:y * s + h2, x * s:x * s + w2] = r[oy:oy + h2, ox:ox + w2]
        return Image.fromarray(out)

    def upscale(self, png: bytes, factor=2) -> bytes:
        """Agrandit l'image (×2) : Real-ESRGAN si installé (vrais détails), sinon Lanczos + netteté."""
        from PIL import Image, ImageFilter
        img = Image.open(io.BytesIO(png)).convert("RGB")
        k = min(factor, 4096 / max(img.size))
        size = (int(img.width * k), int(img.height * k))
        with self._lock:
            model = self._esrgan()
            if model is not None:
                try:
                    img = self._esr_run(model, img).resize(size, Image.LANCZOS)
                    hardware.free_gpu()
                    return self._png(img)
                except RuntimeError as e:
                    hardware.free_gpu()
                    log.warning("Real-ESRGAN a échoué (%s) : agrandissement simple", str(e)[:100])
        img = img.resize(size, Image.LANCZOS).filter(ImageFilter.UnsharpMask(radius=2, percent=70, threshold=2))
        return self._png(img)

    # ---- vidéo
    def video(self, prompt, aspect="16:9", seconds=3, seed=None, negative=NEG_IMAGE, steps=None, progress=None, cancelled=None) -> bytes:
        """Clip animé par IA : Wan 2.1 (jusqu'à 5 s, 480p) si installé, sinon AnimateDiff (2 à 3 s)."""
        with self._lock:
            torch = self._torch()
            gen = torch.Generator(device="cpu").manual_seed(int(seed) if seed not in (None, "", -1) else int.from_bytes(os.urandom(4), "little"))
            if cached(VIDEO_WAN):
                return self._video_wan(prompt, aspect, seconds, gen, negative, steps or 30, progress, cancelled)
            return self._video_animatediff(prompt, aspect, seconds, gen, negative, steps or 20, progress, cancelled)

    def _video_wan(self, prompt, aspect, seconds, gen, negative, steps, progress, cancelled):
        fps_in = 16
        w, h = {"16:9": (832, 480), "9:16": (480, 832), "1:1": (576, 576), "4:3": (704, 528), "3:4": (528, 704), "21:9": (960, 416)}.get(aspect, (832, 480))
        frames = max(17, min(81, int(round(seconds * fps_in)) // 4 * 4 + 1))   # Wan veut 4k+1 images
        pipe = self._wan_pipe()
        kw = dict(prompt=prompt, negative_prompt="blurry, low quality, distorted, deformed, static, watermark, text, jpeg artifacts",
                  height=h, width=w, num_frames=frames, num_inference_steps=steps, guidance_scale=5.0, generator=gen, output_type="pil")
        out = self._call(pipe, "Vidéo", steps, progress, cancelled, **kw)
        imgs = out.frames[0]
        hardware.free_gpu()
        return encode_frames(imgs, fps_in)

    def _video_animatediff(self, prompt, aspect, seconds, gen, negative, steps, progress, cancelled):
        fps_in = 8
        w, h = sizes.size_for(aspect, 768, 8)
        frames, h, w = hardware.clamp_video(int(round(seconds * fps_in)), h, w)
        pipe = self._animate()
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

    def video_upscale(self, src: Path, progress=None, cancelled=None, fps_out=30, max_seconds=12) -> bytes:
        """Améliore une vidéo : chaque image est agrandie par Real-ESRGAN (×2), fluidité 30 images/s, le son est conservé."""
        import re
        from PIL import Image
        ff = config.ffmpeg_path()
        if not ff:
            raise EngineError("FFmpeg est introuvable : relancez INSTALLER_RYME_AI.bat.")
        with self._lock, tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            info = subprocess.run([ff, "-hide_banner", "-i", str(src)], capture_output=True, text=True).stderr
            m = re.search(r"(\d+(?:\.\d+)?) fps", info)
            fps_in = float(m.group(1)) if m else 24.0
            has_audio = "Audio:" in info
            r = subprocess.run([ff, "-y", "-hide_banner", "-loglevel", "error", "-t", str(max_seconds), "-i", str(src), "-vf", "scale='min(iw,960)':-2",
                                str(tmp / "i%04d.png")], capture_output=True, text=True, timeout=600)
            files = sorted(tmp.glob("i*.png"))
            if r.returncode != 0 or not files:
                raise EngineError("Lecture de la vidéo impossible : " + r.stderr[-150:])
            model = self._esrgan()
            imgs = []
            for i, f in enumerate(files):
                _tcheck(cancelled)
                im = Image.open(f).convert("RGB")
                size = (im.width * 2, im.height * 2)
                imgs.append((self._esr_run(model, im).resize(size, Image.LANCZOS) if model is not None else im.resize(size, Image.LANCZOS)))
                if progress:
                    progress("Amélioration", (i + 1) / len(files))
            hardware.free_gpu()
            data = encode_frames(imgs, fps_in, fps_out)
            if has_audio:
                a, o = tmp / "v.mp4", tmp / "o.mp4"
                a.write_bytes(data)
                r = subprocess.run([ff, "-y", "-hide_banner", "-loglevel", "error", "-i", str(a), "-t", str(max_seconds), "-i", str(src), "-map", "0:v", "-map", "1:a:0?",
                                    "-c:v", "copy", "-c:a", "aac", "-shortest", str(o)], capture_output=True, text=True, timeout=600)
                if r.returncode == 0 and o.is_file():
                    return o.read_bytes()
            return data


def encode_frames(imgs, fps_in=8, fps_out=24) -> bytes:   # noqa: C901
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
