"""RYME AI - Vérification de l'environnement (diagnostic).

Vérifie l'installation des dépendances et l'état du moteur.
À lancer : python check_env.py
Renvoie 0 si l'environnement est sain, 1 sinon.
"""
from __future__ import annotations

import importlib
import sys

# (module d'import, nom affiché, requis pour lancer le serveur)
DEPS = [
    ("fastapi", "FastAPI (serveur web)", True),
    ("uvicorn", "Uvicorn (serveur)", True),
    ("pydantic", "Pydantic (modèles)", True),
    ("reportlab", "ReportLab (PDF storyboard)", False),
    ("requests", "Requests (Ollama / diffusion)", False),
    ("torch", "PyTorch (génération GPU)", False),
    ("diffusers", "Diffusers (AnimateDiff)", False),
    ("transformers", "Transformers (modèles)", False),
    ("accelerate", "Accelerate (GPU)", False),
    ("safetensors", "Safetensors (modèles)", False),
    ("imageio", "ImageIO (vidéo)", False),
    ("imageio_ffmpeg", "ImageIO FFmpeg", False),
    ("PIL", "Pillow (images)", False),
    ("numpy", "NumPy", False),
    ("pyttsx3", "pyttsx3 (synthèse vocale)", False),
]


def cpu_only_torch_with_nvidia() -> bool:
    """True si PyTorch est installé SANS CUDA (version « cpu » de pip) alors qu'une carte NVIDIA est présente."""
    try:
        import torch
    except Exception:
        return False
    if getattr(torch.version, "cuda", None):
        return False
    import shutil
    return shutil.which("nvidia-smi") is not None


def main() -> int:
    print("=" * 60)
    print("  RYME AI - Vérification de l'environnement")
    print("=" * 60)

    missing_core = []
    missing_extra = []
    for mod, label, core in DEPS:
        try:
            m = importlib.import_module(mod)
            version = getattr(m, "__version__", "?")
            print(f"  [OK]      {label:34s} {version}")
        except Exception as exc:  # noqa: BLE001
            status = "CORE" if core else "option"
            print(f"  [MANQUANT] {label:33s} {status} - {exc}")
            if core:
                missing_core.append(label)
            else:
                missing_extra.append(label)

    # --- état du GPU / CUDA ---
    print("-" * 60)
    try:
        import torch  # noqa: F401
        torch_ok = True
    except Exception:
        torch_ok = False

    if torch_ok:
        try:
            import torch
            cuda = torch.cuda.is_available()
            if cuda:
                print(f"  [GPU]     CUDA disponible : {torch.cuda.get_device_name(0)}")
            else:
                print("  [GPU]     CUDA indisponible - génération sur CPU (lente)")
                if cpu_only_torch_with_nvidia():
                    print("  [GPU]     PyTorch est la version SANS CUDA alors qu'une carte NVIDIA est présente.")
                    print("            Lancez fix_cuda.bat pour installer PyTorch avec CUDA.")
        except Exception as exc:  # noqa: BLE001
            print(f"  [GPU]     Erreur de détection : {exc}")
    else:
        print("  [GPU]     PyTorch non installe - GPU indisponible")

    print("-" * 60)
    if "--cuda-fix-needed" in sys.argv:
        return 3 if cpu_only_torch_with_nvidia() else 0
    if missing_core:
        print(f"RESULTAT : ENVIRONNEMENT NON SAIN - manquant (requis) : {', '.join(missing_core)}")
        print("  Corrigez avec : .venv\\Scripts\\python.exe -m pip install -r requirements.txt")
        return 1
    if missing_extra:
        print(f"RESULTAT : Environnement OK ({len(missing_extra)} dépendance(s) optionnelle(s) manquante(s), non bloquante).")
        return 0
    print("RESULTAT : ENVIRONNEMENT SAIN - tout est prêt pour lancer RYME AI.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
