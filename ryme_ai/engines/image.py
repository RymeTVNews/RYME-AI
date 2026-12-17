"""Génération d'image à partir de texte (text-to-image), 100% local.

Utilise le pipeline **Stable Diffusion** (diffusers + PyTorch). Optimisé pour
la **carte graphique** : détection CUDA robuste, CPU offload pour faible VRAM,
messages de statut clairs.
"""
from __future__ import annotations

import io
import logging
import os

import numpy as np

from .. import config, hardware
from . import EngineError, has_diffusers, has_torch

log = logging.getLogger("ryme.image")

_pipe = None
_device_info: str = ""


def _detect_device() -> tuple[str, str]:
    try:
        import torch
        if torch.cuda.is_available():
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
        from diffusers import StableDiffusionPipeline
    except Exception as exc:
        raise EngineError(f"Impossible d'initialiser le moteur image : {exc}") from exc

    os.environ.setdefault("HF_HOME", str(config.MODEL_DIR))

    device, info = _detect_device()
    _device_info = info
    log.info("Device image : %s", info)
    dtype = torch.float16 if device != "cpu" else torch.float32

    try:
        log.info("Chargement du pipeline Stable Diffusion (téléchargement auto)...")
        try:
            _pipe = StableDiffusionPipeline.from_pretrained(
                config.IMAGE_MODEL, torch_dtype=dtype, local_files_only=False,
                variant="fp16" if dtype == torch.float16 else None,
            )
        except (OSError, ValueError):
            _pipe = StableDiffusionPipeline.from_pretrained(
                config.IMAGE_MODEL, torch_dtype=dtype, local_files_only=False,
            )
        if device != "cpu":
            if hardware.profile()["offload"]:
                try:
                    _pipe.enable_model_cpu_offload()
                    log.info("CPU offload activé (économie de VRAM).")
                except Exception:
                    _pipe.to(device)
            else:
                _pipe.to(device)  # 12 Go de VRAM : tout sur la carte graphique
        else:
            _pipe.to("cpu")
        _pipe.set_progress_bar_config(disable=True)
        log.info("Pipeline image prête sur %s.", info)
    except RuntimeError as exc:
        msg = str(exc).lower()
        if "out of memory" in msg or "oom" in msg:
            raise EngineError(
                "Dépassement de mémoire (VRAM/RAM). Réduisez la résolution. "
                f"Détail : {exc}"
            ) from exc
        raise EngineError(f"Échec du chargement du modèle image : {exc}") from exc
    except Exception as exc:
        raise EngineError(f"Échec du chargement du modèle image : {exc}") from exc
    return _pipe


def generate_image(
    prompt: str,
    negative_prompt: str = "low quality, blurry",
    size: int | None = None,
    steps: int | None = None,
) -> bytes:
    """Génère une image PNG à partir d'un texte. Renvoie les bytes PNG."""
    hardware.release_ollama()  # libère la VRAM prise par le modèle de chat
    pipe = _get_pipe()
    try:
        import torch
    except Exception as exc:
        raise EngineError(str(exc)) from exc

    steps = steps or config.IMAGE_STEPS
    size = size or config.IMAGE_SIZE
    generator = torch.Generator(device="cpu").manual_seed(42)
    try:
        out = pipe(
            prompt=prompt,
            negative_prompt=negative_prompt,
            num_inference_steps=steps,
            height=size,
            width=size,
            generator=generator,
        )
    except RuntimeError as exc:
        msg = str(exc).lower()
        if "out of memory" in msg or "oom" in msg:
            raise EngineError(
                "Dépassement de mémoire. Réduisez la résolution. Détail : "
                f"{exc}"
            ) from exc
        raise EngineError(f"Échec de la génération d'image : {exc}") from exc

    img = out.images[0]
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def status() -> dict:
    if not has_torch() or not has_diffusers():
        return {
            "ready": False,
            "reason": "PyTorch/diffusers non installés. Lancez l'installateur complet (install.bat).",
            "model": config.IMAGE_MODEL,
            "device": "indisponible",
        }
    device, info = _detect_device()
    if device == "cpu":
        return {
            "ready": True,
            "reason": f"Moteur Stable Diffusion — {info}. Génération lente (pas de GPU CUDA).",
            "model": config.IMAGE_MODEL,
            "device": info,
        }
    try:
        _get_pipe()
        return {
            "ready": True,
            "reason": f"Moteur Stable Diffusion chargé sur {info}.",
            "model": config.IMAGE_MODEL,
            "device": info,
        }
    except EngineError as exc:
        return {
            "ready": False,
            "reason": str(exc),
            "model": config.IMAGE_MODEL,
            "device": info,
        }
