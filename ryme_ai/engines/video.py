"""Génération de vidéo à partir de texte (text-to-video), 100% local.

Utilise le pipeline **AnimateDiff** (diffusers + PyTorch). Le modèle est
téléchargé automatiquement au premier usage et mis en cache localement.

Optimisé pour la **carte graphique** :
  - Détection CUDA robuste (GPU NVIDIA) ; repli CPU sinon.
  - Memory management : model CPU offload pour cartes à faible VRAM.
  - Messages de statut clairs (moteur, GPU, mémoire).
  - Gestion d'erreurs explicites (OOM, modèles, CUDA).
"""
from __future__ import annotations

import logging
import os

import numpy as np

from .. import config, hardware
from . import EngineError, has_diffusers, has_torch

log = logging.getLogger("ryme.video")

_pipe = None
_device_info: str = ""


def _detect_device() -> tuple[str, str]:
    """Détecte le meilleur device disponible. Renvoie (device, info)."""
    try:
        import torch
        if torch.cuda.is_available():
            dev_count = torch.cuda.device_count()
            name = torch.cuda.get_device_name(0)
            try:
                vram_gb = torch.cuda.get_device_properties(0).total_memory / (1024 ** 3)
                info = f"CUDA · {name} · {vram_gb:.1f} Go VRAM"
            except Exception:
                info = f"CUDA · {name}"
            return "cuda", info
        if hasattr(torch, "mps") and torch.backends.mps.is_available():
            return "mps", "Apple MPS"
    except Exception:
        pass
    return "cpu", "CPU (pas de GPU CUDA détecté — génération lente)"


def _get_pipe():
    global _pipe, _device_info
    if _pipe is not None:
        return _pipe
    if not has_torch():
        raise EngineError("PyTorch n'est pas installé. Lancez l'installateur complet.")
    if not has_diffusers():
        raise EngineError("diffusers n'est pas installé. Lancez l'installateur complet.")

    try:
        import torch
        from diffusers import AnimateDiffPipeline, DDIMScheduler, MotionAdapter
    except Exception as exc:  # pragma: no cover
        raise EngineError(f"Impossible d'initialiser le moteur vidéo : {exc}") from exc

    os.environ.setdefault("HF_HOME", str(config.MODEL_DIR))

    device, device_info = _detect_device()
    _device_info = device_info
    log.info("Device vidéo : %s", device_info)

    # float16 seulement sur GPU (CPU n'supporte pas bien float16)
    dtype = torch.float16 if device != "cpu" else torch.float32

    try:
        log.info("Chargement du pipeline AnimateDiff (téléchargement auto au 1er lancement)...")
        log.info("Modèle : %s", config.VIDEO_BASE_MODEL)

        motion_adapter = MotionAdapter.from_pretrained(
            config.VIDEO_MOTION_MODEL, torch_dtype=dtype, local_files_only=False
        )
        kw = dict(motion_adapter=motion_adapter, torch_dtype=dtype, local_files_only=False)
        try:
            # variante fp16 : téléchargement 2 fois plus léger sur carte graphique
            _pipe = AnimateDiffPipeline.from_pretrained(
                config.VIDEO_BASE_MODEL, variant="fp16" if dtype == torch.float16 else None, **kw
            )
        except (OSError, ValueError):
            _pipe = AnimateDiffPipeline.from_pretrained(config.VIDEO_BASE_MODEL, **kw)
        _pipe.scheduler = DDIMScheduler.from_pretrained(
            config.VIDEO_BASE_MODEL,
            subfolder="scheduler",
            clip_sample=False,
            timestep_spacing="linspace",
            beta_schedule="linear",
            steps_offset=1,
        )
        _pipe.vae.enable_slicing()

        if device != "cpu":
            if hardware.profile()["offload"]:
                # Carte à faible VRAM : les poids restent sur le processeur (plus lent, évite les erreurs mémoire)
                try:
                    _pipe.enable_model_cpu_offload()
                    log.info("CPU offload activé (économie de VRAM).")
                except Exception:
                    _pipe.to(device)
            else:
                # RTX 3080 Ti 12 Go : tout sur la carte graphique (2 à 3 fois plus rapide)
                _pipe.to(device)
                log.info("Pipeline entièrement sur la carte graphique.")
        else:
            _pipe.to("cpu")
            _pipe.enable_sequential_cpu_offload()

        _pipe.set_progress_bar_config(disable=True)
        log.info("Pipeline vidéo prête sur %s.", device_info)
    except RuntimeError as exc:
        msg = str(exc).lower()
        if "out of memory" in msg or "oom" in msg:
            raise EngineError(
                "Dépassement de mémoire (VRAM/RAM). Réduisez les frames/étapes "
                "dans l'interface, ou fermez d'autres applications. "
                f"Détail : {exc}"
            ) from exc
        raise EngineError(
            f"Échec du chargement du modèle vidéo : {exc}. "
            "Vérifiez la connexion (téléchargement du modèle) ou l'espace disque."
        ) from exc
    except Exception as exc:
        raise EngineError(
            f"Échec du chargement du modèle vidéo : {exc}. "
            "Vérifiez la connexion (téléchargement du modèle) ou l'espace disque."
        ) from exc
    return _pipe


def generate_frames(
    prompt: str,
    negative_prompt: str = "low quality, blurry, watermark",
    frames: int | None = None,
    steps: int | None = None,
    height: int | None = None,
    width: int | None = None,
    fps: int | None = None,
    progress_cb=None,
    seed: int = 42,
) -> tuple[np.ndarray, int]:
    """Génère une séquence de frames (T, H, W, C) uint8 à partir d'un texte.
    Renvoie (frames, fps)."""
    hardware.release_ollama()  # libère la VRAM prise par le modèle de chat
    pipe = _get_pipe()
    try:
        import torch
    except Exception as exc:
        raise EngineError(f"PyTorch indisponible : {exc}") from exc

    frames = frames or config.VIDEO_FRAMES
    steps = steps or config.VIDEO_STEPS
    height = height or config.VIDEO_HEIGHT
    width = width or config.VIDEO_WIDTH
    fps = fps or config.VIDEO_FPS
    frames, height, width = hardware.clamp_video(frames, height, width)

    device, _ = _detect_device()
    generator = torch.Generator(device="cpu").manual_seed(seed)
    kwargs = dict(
        prompt=prompt,
        negative_prompt=negative_prompt,
        num_frames=frames,
        num_inference_steps=steps,
        height=height,
        width=width,
        generator=generator,
    )
    # images PIL : format de sortie identique pour toutes les versions de diffusers
    kwargs["output_type"] = "pil"
    if progress_cb:
        import inspect
        params = inspect.signature(pipe.__call__).parameters
        if "callback_on_step_end" in params:
            def _cb_end(pipe_obj, step, timestep, callback_kwargs):
                try:
                    progress_cb(min(1.0, (step + 1) / steps))
                except Exception:
                    pass
                return callback_kwargs
            kwargs["callback_on_step_end"] = _cb_end
        elif "callback" in params:
            def _cb(step, timestep, latents):
                try:
                    progress_cb(min(1.0, step / steps))
                except Exception:
                    pass
            kwargs["callback"] = _cb
            kwargs["callback_steps"] = 1

    try:
        try:
            out = pipe(**kwargs)
        except RuntimeError as exc:
            if "out of memory" not in str(exc).lower() or hardware.profile()["offload"]:
                raise
            # Mémoire de la carte saturée : on bascule automatiquement en mode économe et on réessaie une fois
            log.warning("VRAM saturée : passage en mode CPU offload et nouvel essai.")
            hardware.free_gpu()
            pipe.enable_model_cpu_offload()
            out = pipe(**kwargs)
    except RuntimeError as exc:
        msg = str(exc).lower()
        if "out of memory" in msg or "oom" in msg:
            raise EngineError(
                "Dépassement de mémoire pendant la génération. Réduisez les "
                "frames, étapes ou résolution dans l'interface. Détail : "
                f"{exc}"
            ) from exc
        raise EngineError(f"Échec de la génération vidéo : {exc}") from exc

    frames_np = _to_uint8_frames(out.frames[0])
    hardware.free_gpu()
    return frames_np, fps


def _to_uint8_frames(frames) -> np.ndarray:
    """Convertit la sortie du pipeline (liste d'images PIL, ou tableau) en (T, H, W, C) uint8."""
    if isinstance(frames, np.ndarray):
        arr = frames
        if arr.dtype != np.uint8:
            arr = (np.clip(arr, 0, 1) * 255).round().astype(np.uint8)
        if arr.ndim == 4 and arr.shape[0] in (1, 3) and arr.shape[-1] not in (1, 3, 4):
            arr = arr.transpose(1, 2, 3, 0)  # (C, T, H, W) -> (T, H, W, C)
        return arr
    return np.stack([np.asarray(f.convert("RGB")) for f in frames]).astype(np.uint8)


def generate_video(
    prompt: str,
    negative_prompt: str = "low quality, blurry, watermark",
    frames: int | None = None,
    steps: int | None = None,
    height: int | None = None,
    width: int | None = None,
    fps: int | None = None,
    progress_cb=None,
    seed: int = 42,
) -> bytes:
    """Génère une vidéo (.mp4) à partir d'un texte. Renvoie les bytes MP4."""
    frames_np, fps = generate_frames(
        prompt=prompt,
        negative_prompt=negative_prompt,
        frames=frames,
        steps=steps,
        height=height,
        width=width,
        fps=fps,
        progress_cb=progress_cb,
        seed=seed,
    )
    mp4 = encode_mp4(frames_np, fps)
    return mp4


def encode_mp4(frames_np: np.ndarray, fps: int) -> bytes:
    """Encode une séquence de frames (T, H, W, C) uint8 en MP4 via imageio."""
    import os
    import tempfile

    import imageio.v2 as imageio

    path = tempfile.NamedTemporaryFile(suffix=".mp4", delete=False).name
    try:
        writer = imageio.get_writer(path, format="FFMPEG", fps=fps, codec="libx264", quality=7)
        try:
            for frame in frames_np:
                writer.append_data(frame)
        finally:
            writer.close()
        return open(path, "rb").read()
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def status() -> dict:
    """Statut du moteur vidéo avec infos GPU."""
    if not has_torch():
        return {
            "ready": False,
            "reason": "PyTorch non installé. Lancez l'installateur complet (install.bat).",
            "model": config.VIDEO_BASE_MODEL,
            "device": "indisponible",
        }
    if not has_diffusers():
        return {
            "ready": False,
            "reason": "diffusers non installé. Lancez l'installateur complet (install.bat).",
            "model": config.VIDEO_BASE_MODEL,
            "device": _device_info or "inconnu",
        }
    device, info = _detect_device()
    if device == "cpu":
        return {
            "ready": True,
            "reason": f"Moteur AnimateDiff — {info}. La génération sera lente (pas de GPU CUDA).",
            "model": config.VIDEO_BASE_MODEL,
            "device": info,
        }
    try:
        _get_pipe()
        return {
            "ready": True,
            "reason": f"Moteur AnimateDiff chargé sur {info}.",
            "model": config.VIDEO_BASE_MODEL,
            "device": info,
        }
    except EngineError as exc:
        return {
            "ready": False,
            "reason": str(exc),
            "model": config.VIDEO_BASE_MODEL,
            "device": info,
        }
