"""État des moteurs de création (modèles présents ? carte graphique ?)."""
from .. import config
from . import engine as E


def image_ready() -> bool:
    return E.has_libs() and E.cached(E.IMAGE_MODEL)


def video_ready() -> bool:
    return E.has_libs() and E.cached(E.VIDEO_BASE) and E.cached(E.VIDEO_MOTION)


def video_mode() -> str:
    """'ia' (AnimateDiff installé) ou 'images' (images animées par zoom / panoramique)."""
    return "ia" if video_ready() else "images"


def missing(feature: str) -> list:
    if not E.has_libs():
        return ["PyTorch + diffusers"]
    need = {"image": [E.IMAGE_MODEL], "edit": [E.IMAGE_MODEL], "video": [E.VIDEO_BASE, E.VIDEO_MOTION]}.get(feature, [])
    return [m for m in need if not E.cached(m)]


def status() -> dict:
    img = image_ready()
    from . import hardware
    prof = hardware.profile()
    return {"ready": {"image": img, "edit": img, "upscale": E.has_libs(), "video": video_ready() or img},
            "video_mode": video_mode(), "engine": E.IMAGE_MODEL, "video_engine": E.VIDEO_BASE.split("/")[-1] + " + AnimateDiff",
            "libs": E.has_libs(), "cuda": E.cuda_ok(), "gpu": prof["gpu"], "vram_gb": prof["vram_gb"], "ram_gb": prof["ram_gb"],
            "cpu": not E.cuda_ok(), "missing_image": missing("image"), "missing_video": missing("video")}
