"""Catalogue des modèles : où ils vont, ce qui est installé, quelle qualité vidéo la carte permet."""
import json
from pathlib import Path
from .. import config

_CAT = json.loads((Path(__file__).parent / "models.json").read_text(encoding="utf-8"))
FILES = {f["id"]: f for f in _CAT["files"]}
PACKS = _CAT["packs"]

# modèles nécessaires à chaque fonction
NEEDS = {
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


def tier(vram: float | None = None) -> str:
    """'pro' si la carte a 20 Go ou plus et que les modèles Pro sont installés, sinon 'standard'."""
    if config.VIDEO_TIER in ("standard", "pro"):
        return config.VIDEO_TIER
    v = config.vram_gb() if vram is None else vram
    return "pro" if v >= 20 and not missing("video_pro") else "standard"


def status() -> dict:
    feats = {k: {"ready": not missing(k), "missing": missing(k)} for k in NEEDS}
    return {"features": feats, "tier": tier(), "vram_gb": round(config.vram_gb(), 1), "comfy_dir": str(config.COMFY_DIR)}
