"""Catalogue des modèles : où ils vont, ce qui est installé, quelle qualité vidéo la carte permet."""
import json
from pathlib import Path
from .. import config

_CAT = json.loads((Path(__file__).parent / "models.json").read_text(encoding="utf-8"))
FILES = {f["id"]: f for f in _CAT["files"]}
PACKS = _CAT["packs"]

# modèles nécessaires à chaque fonction
NEEDS = {
    "image_cpu": ["sd15", "lcm_lora"],
    "edit_cpu": ["sd15", "lcm_lora"],
    "image_klein": ["klein_dist_unet", "qwen_fp8", "klein_vae"],
    "edit_klein": ["klein_dist_unet", "qwen_fp8", "klein_vae"],
    "image": ["z_unet", "qwen", "z_vae"],
    "edit": ["klein_unet", "qwen", "klein_vae"],
    "upscale": ["esrgan"],
    "video": ["wan5_unet", "wan5_vae", "umt5"],
    "video_pro": ["wan14_t2v_high", "wan14_t2v_low", "wan14_i2v_high", "wan14_i2v_low",
                  "lora_t2v_high", "lora_t2v_low", "lora_i2v_high", "lora_i2v_low", "wan21_vae", "umt5"],
}


def path_of(file_id: str) -> Path:
    return config.COMFY_DIR / "models" / FILES[file_id]["dest"]


def installed(file_id: str) -> bool:
    p = path_of(file_id)
    try:
        return p.is_file() and p.stat().st_size > 1_000_000
    except OSError:
        return False


def name_of(file_id: str) -> str:
    """Nom de fichier tel que ComfyUI le liste dans ses menus."""
    return Path(FILES[file_id]["dest"]).name


def missing(feature: str) -> list:
    return [FILES[i]["dest"] for i in NEEDS[feature] if not installed(i)]


def image_feature() -> str:
    """Moteur d'image à utiliser : Z-Image-Turbo (complet), Flux.2 Klein distillé (Compact) ou Stable Diffusion 1.5 + LCM (Processeur)."""
    order = ["image_cpu", "image", "image_klein"] if config.CPU_MODE else ["image", "image_klein", "image_cpu"]
    for f in order:
        if not missing(f):
            return f
    return order[0]


def edit_feature() -> str:
    order = ["edit_cpu", "edit", "edit_klein"] if config.CPU_MODE else ["edit", "edit_klein", "edit_cpu"]
    for f in order:
        if not missing(f):
            return f
    return order[0]


def engine() -> str:
    return {"image": "zimage", "image_klein": "klein", "image_cpu": "sd15"}[image_feature()]


def klein_distilled() -> bool:
    """Vrai si on crée/retouche avec la version distillée (4 étapes) : édition Compact."""
    return image_feature() == "image_klein"


def video_mode(vram: float | None = None) -> str:
    """'pro', 'standard' (génération vidéo par IA) ou 'images' (édition Compact : images animées par ffmpeg)."""
    if config.VIDEO_TIER == "images" or config.CPU_MODE:
        return "images"
    if config.VIDEO_TIER == "pro" and not missing("video_pro"):
        return "pro"
    if not missing("video") or not missing("video_pro"):
        return tier(vram)
    return "images"


def tier(vram: float | None = None) -> str:
    """'pro' si la carte a 20 Go ou plus et que les modèles Pro sont installés, sinon 'standard'."""
    if config.VIDEO_TIER in ("standard", "pro"):
        return config.VIDEO_TIER
    if missing("video") and not missing("video_pro"):
        return "pro"
    v = config.vram_gb() if vram is None else vram
    return "pro" if v >= 20 and not missing("video_pro") else "standard"


def status() -> dict:
    feats = {k: {"ready": not missing(k), "missing": missing(k)} for k in NEEDS}
    vm = video_mode()
    img_ok = not missing(image_feature())
    ready = {"image": img_ok, "edit": not missing(edit_feature()), "upscale": not missing("upscale"),
             "video": img_ok if vm == "images" else not missing("video" if vm == "standard" else "video_pro")}
    return {"features": feats, "ready": ready, "video_mode": vm, "engine": engine(), "cpu": config.CPU_MODE, "tier": tier(), "vram_gb": round(config.vram_gb(), 1), "comfy_dir": str(config.COMFY_DIR)}
