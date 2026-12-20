"""Diagnostic du moteur de création : explique en français pourquoi une image ou une vidéo ne se crée pas."""
import time
from .. import config
from . import engine as E, hardware, models as M


def report(eng=None) -> dict:
    checks = []

    def add(name, ok, detail=""):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    libs = E.has_libs()
    add("PyTorch et diffusers installés", libs, "" if libs else "absents : relancez INSTALLER_REPARER.bat")
    if libs:
        import torch
        cuda = E.cuda_ok()
        prof = hardware.profile()
        if cuda:
            add("Carte graphique utilisée (CUDA)", True, f"{prof['gpu']} ({prof['vram_gb']} Go)")
        elif getattr(torch.version, "cuda", None) is None:
            add("Carte graphique utilisée (CUDA)", False, "PyTorch est la version sans CUDA : lancez fix_cuda.bat (ou INSTALLER_REPARER.bat)")
        else:
            add("Carte graphique utilisée (CUDA)", False, "CUDA indisponible : pilote NVIDIA absent ou trop ancien (528 minimum). Relancez INSTALLER_REPARER.bat puis redémarrez le PC")
    for label, key, repo in (("Modèle d'images", "image", E.IMAGE_HQ), ("Modèle de vidéo (Wan 2.1)", "video", E.VIDEO_WAN)):
        miss = M.missing(key)
        add(label, not miss, "" if not miss else "pas encore téléchargé : " + ", ".join(miss) + " → INSTALLER_REPARER.bat")
    add("Qualité maximale des images (SDXL 1.0)", E.cached(E.IMAGE_HQ), "" if E.cached(E.IMAGE_HQ) else "absent : seules les images rapides (Turbo) sont possibles → INSTALLER_REPARER.bat")
    add("Agrandissement par IA (Real-ESRGAN)", E.esrgan_ready(), "" if E.esrgan_ready() else "absent : agrandissement simple utilisé → INSTALLER_REPARER.bat")
    add("FFmpeg (montage vidéo)", bool(config.ffmpeg_path()), "" if config.ffmpeg_path() else "introuvable : relancez INSTALLER_RYME_AI.bat")
    return {"ok": all(c["ok"] for c in checks), "checks": checks}


def smoke(eng=None) -> dict:
    """Crée une petite image de test pour vérifier tout le trajet."""
    t0 = time.time()
    if not E.has_libs():
        return {"ok": False, "message": "PyTorch / diffusers absents : relancez INSTALLER_REPARER.bat.", "seconds": 0}
    miss = M.missing("image")
    if miss:
        return {"ok": False, "message": "Modèle d'images pas encore téléchargé : relancez INSTALLER_REPARER.bat.", "seconds": 0}
    try:
        data = (eng or E.engine).image("a red apple on a table", 256, 256, seed=1, steps=2)
        return {"ok": bool(data), "message": "Test réussi : RYME AI crée des images" + (" sur la carte graphique." if E.cuda_ok() else " (sur le processeur : lent)."),
                "seconds": round(time.time() - t0, 1)}
    except E.EngineError as e:
        return {"ok": False, "message": str(e), "seconds": round(time.time() - t0, 1)}
