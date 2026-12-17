"""Détection du matériel et réglages adaptés (cible : 16 Go de RAM, RTX 3080 Ti 12 Go, SSD/SATA, Windows 10 64 bits)."""
from __future__ import annotations

import json
import logging
import os
import sys
import urllib.request

from . import config

log = logging.getLogger("ryme.hardware")


def ram_gb() -> float:
    """Mémoire vive totale en Go (0 si inconnue)."""
    try:
        if sys.platform.startswith("win"):
            import ctypes

            class MEMSTAT(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]
            m = MEMSTAT()
            m.dwLength = ctypes.sizeof(MEMSTAT)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return round(m.ullTotalPhys / 1024 ** 3, 1)
        with open("/proc/meminfo", encoding="utf-8") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    return round(int(line.split()[1]) / 1024 ** 2, 1)
    except Exception:
        pass
    return 0.0


def gpu() -> tuple[str, float]:
    """(nom, VRAM en Go) de la carte CUDA, ou ('', 0)."""
    try:
        import torch
        if torch.cuda.is_available():
            p = torch.cuda.get_device_properties(0)
            return torch.cuda.get_device_name(0), round(p.total_memory / 1024 ** 3, 1)
    except Exception:
        pass
    return "", 0.0


def profile() -> dict:
    """Réglages selon la machine. Les variables d'environnement RYME_* restent prioritaires."""
    ram = ram_gb()
    name, vram = gpu()
    force = os.environ.get("RYME_OFFLOAD", "").lower()
    if vram >= 10:
        # 12 Go de VRAM : tout le modèle reste sur la carte (rapide) ; le processeur ne sert qu'en secours
        offload = False
        max_frames, max_pixels = 24, 512 * 768
        tier = "gpu12"
    elif vram >= 6:
        offload, max_frames, max_pixels, tier = True, 16, 512 * 512, "gpu8"
    else:
        offload, max_frames, max_pixels, tier = True, 8, 384 * 384, "cpu"
    if force in ("1", "true", "oui"):
        offload = True
    elif force in ("0", "false", "non"):
        offload = False
    if 0 < ram < 12:  # peu de RAM : on limite les frames pour éviter de saturer Windows
        max_frames = min(max_frames, 16)
    return {"tier": tier, "gpu": name, "vram_gb": vram, "ram_gb": ram, "offload": offload,
            "max_frames": max_frames, "max_pixels": max_pixels}


def clamp_video(frames: int, height: int, width: int) -> tuple[int, int, int]:
    """Ramène frames / résolution dans ce que la carte supporte (multiples de 8)."""
    p = profile()
    frames = max(2, min(int(frames), p["max_frames"]))
    while height * width > p["max_pixels"] and height > 256 and width > 256:
        height, width = int(height * 0.9) // 8 * 8, int(width * 0.9) // 8 * 8
    return frames, height // 8 * 8, width // 8 * 8


def release_ollama() -> None:
    """Décharge le modèle de chat d'Ollama pour libérer la VRAM avant de créer une image ou une vidéo."""
    try:
        req = urllib.request.Request(
            config.OLLAMA_URL.rstrip("/") + "/api/generate",
            data=json.dumps({"model": config.OLLAMA_MODEL, "keep_alive": 0}).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
        urllib.request.urlopen(req, timeout=3).read()
    except Exception:
        pass


def free_gpu() -> None:
    try:
        import gc
        import torch
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass
