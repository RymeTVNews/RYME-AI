"""État des moteurs de création (modèles présents ? carte graphique ?)."""
from .. import config
from . import engine as E


def image_ready() -> bool:
    return E.has_libs() and (E.cached(E.IMAGE_MODEL) or E.cached(E.IMAGE_HQ))


def _animatediff() -> bool:
    return E.cached(E.VIDEO_BASE) and E.cached(E.VIDEO_MOTION)


def video_ready() -> bool:
    return E.has_libs() and (E.cached(E.VIDEO_WAN) or _animatediff())


def video_mode() -> str:
    """'wan' (Wan 2.1, meilleur), 'ia' (AnimateDiff) ou 'images' (images animées par zoom / panoramique)."""
    if not E.has_libs():
        return "images"
    return "wan" if E.cached(E.VIDEO_WAN) else "ia" if _animatediff() else "images"


def missing(feature: str) -> list:
    if not E.has_libs():
        return ["PyTorch + diffusers"]
    if feature in ("image", "edit"):
        return [] if (E.cached(E.IMAGE_MODEL) or E.cached(E.IMAGE_HQ)) else [E.IMAGE_HQ]
    if feature == "video":
        return [] if (E.cached(E.VIDEO_WAN) or _animatediff()) else [E.VIDEO_WAN]
    return []


def status() -> dict:
    img = image_ready()
    from . import hardware
    prof = hardware.profile()
    vm = video_mode()
    return {"ready": {"image": img, "edit": img, "upscale": E.has_libs(), "video": video_ready() or img},
            "video_mode": vm, "engine": E.IMAGE_HQ if E.cached(E.IMAGE_HQ) else E.IMAGE_MODEL,
            "hq_images": E.cached(E.IMAGE_HQ), "esrgan": E.esrgan_ready(),
            "video_engine": {"wan": "Wan 2.1", "ia": "AnimateDiff", "images": "images animées"}[vm],
            "libs": E.has_libs(), "cuda": E.cuda_ok(), "gpu": prof["gpu"], "vram_gb": prof["vram_gb"], "ram_gb": prof["ram_gb"],
            "cpu": not E.cuda_ok(), "missing_image": missing("image"), "missing_video": missing("video")}
