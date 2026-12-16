import os
from pathlib import Path

OLLAMA_URL = os.getenv("RYME_OLLAMA_URL", "http://127.0.0.1:11434")
LITE = os.getenv("RYME_LITE", "0") == "1"   # PC sans carte NVIDIA : petit modèle, pas de création par IA
NAME = "RYME AI LITE" if LITE else "RYME AI"
MODEL = os.getenv("RYME_MODEL", "qwen3:4b" if LITE else "qwen3:14b")
FAST_MODEL = os.getenv("RYME_FAST_MODEL", "qwen3:1.7b" if LITE else MODEL)   # mode rapide : conversation sans outils
FAST_NUM_CTX = int(os.getenv("RYME_FAST_NUM_CTX", "2048"))
MAX_TOKENS = int(os.getenv("RYME_MAX_TOKENS", "800"))   # longueur maximale d'une réponse
STUDIO_MODEL = os.getenv("RYME_STUDIO_MODEL", "")   # modèle des agents image/vidéo (par défaut : le modèle principal)
STUDIO_TOKENS = int(os.getenv("RYME_STUDIO_TOKENS", "2200"))
AUTO_SEARCH = os.getenv("RYME_AUTO_SEARCH", "1") != "0"   # recherche web avant chaque réponse
SEARCH_RESULTS = int(os.getenv("RYME_SEARCH_RESULTS", "4"))
SEARCH_TIMEOUT = int(os.getenv("RYME_SEARCH_TIMEOUT", "8"))
KEEP_ALIVE = os.getenv("RYME_KEEP_ALIVE", "30m")        # garde le modèle en mémoire (évite les rechargements lents)
VISION_MODEL = os.getenv("RYME_VISION_MODEL", "moondream")   # optionnel : décrit les images importées
COMFYUI_URL = os.getenv("RYME_COMFYUI_URL", "http://127.0.0.1:8188")
CHECKPOINT = os.getenv("RYME_CHECKPOINT", "sd_xl_base_1.0.safetensors")
NUM_CTX = int(os.getenv("RYME_NUM_CTX", "4096" if LITE else "6144"))
THINK = os.getenv("RYME_THINK", "0") == "1"   # réflexion longue de qwen3 (plus lent)
MAX_STEPS = int(os.getenv("RYME_MAX_STEPS", "10"))
MAX_FILE_CHARS = int(os.getenv("RYME_MAX_FILE_CHARS", "6000" if LITE else "20000"))   # taille montrée au modèle
MAX_TOOL_CHARS = int(os.getenv("RYME_MAX_TOOL_CHARS", "3000" if LITE else "8000"))
MAX_UPLOAD_BYTES = 15_000_000

WORKSPACE = Path(os.getenv("RYME_WORKSPACE", Path.home() / "RYME_workspace")).resolve()
IMAGES_DIR = WORKSPACE / "images"
IMAGES_DIR.mkdir(parents=True, exist_ok=True)


STYLE = ("Réponds TOUJOURS en français, même si on te parle dans une autre langue (sauf demande explicite). "
         "Sois direct et court : 1 à 3 phrases, sans introduction, sans conclusion, sans répéter la question. "
         "Ne fais pas plus long que si on te le demande. "
         "Pour les faits, l'actualité, les prix ou tout ce qui peut avoir changé, appuie-toi sur les résultats de recherche web fournis avec la question, "
         "et sur l'outil web_search si nécessaire ; n'invente jamais.")


def fast_prompt() -> str:
    return (f"Tu es {NAME}. {STYLE} "
            "Si la demande exige de lire ou modifier des fichiers, de chercher sur le web ou de lancer une commande, "
            "réponds seulement : « Passez en mode Agent (liste Mode, en haut de la page). »")


def ffmpeg_path():
    """ffmpeg (conversion des vidéos en MP4) : dans le PATH ou dans le dossier d'installation de winget."""
    import glob
    import shutil
    p = shutil.which("ffmpeg")
    if p:
        return p
    pat = os.path.join(os.getenv("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Packages", "Gyan.FFmpeg*", "**", "ffmpeg.exe")
    found = glob.glob(pat, recursive=True)
    return found[0] if found else None


def system_prompt(root: Path) -> str:
    tools = ("lire, chercher, créer et modifier des fichiers, lancer des commandes et du Python, "
             "chercher sur le web, lire une page web, tenir une liste de tâches"
             + ("" if LITE else ", générer des images et des vidéos par IA"))
    p = (f"Tu es {NAME}, un assistant IA local et autonome, proche de Claude Code.\n"
         + STYLE + "\n"
         f"Dossier de travail : {root}\n"
         f"Tu peux : {tools}.\n"
         "Règles : lis un fichier avant de le modifier ; pour une petite modification utilise edit_file ; "
         "pour une tâche en plusieurs étapes, note-les avec update_tasks ; n'invente jamais le contenu d'un fichier.\n"
         "Si l'utilisateur envoie un fichier joint, son contenu est dans le message.")
    if not LITE:
        p += "\nPour une image ou une vidéo réalistes, appelle generate_image ou generate_video (description en anglais) sans mettre de lien dans ta réponse."
    mem = root / "RYME.md"
    if mem.is_file():
        try:
            p += "\n\nInstructions du projet (RYME.md) :\n" + mem.read_text(encoding="utf-8", errors="replace")[:1500]
        except OSError:
            pass
    return p


# ---- Atelier image / vidéo (édition GPU) ----
_ROOT = Path(__file__).resolve().parent.parent
COMFY_LOG = Path(os.getenv("RYME_COMFY_LOG", _ROOT / "logs" / "comfyui.log"))   # journal de ComfyUI (écrit par LANCER_RYME_AI.bat)
COMFY_DIR = Path(os.getenv("RYME_COMFY_DIR", _ROOT / "ComfyUI_windows_portable" / "ComfyUI"))   # dossier « ComfyUI » (contient models/)
MEDIA_DIR = WORKSPACE / "media"
MEDIA_DIR.mkdir(parents=True, exist_ok=True)
CPU_MODE = os.getenv("RYME_CPU", "0") == "1"   # édition Processeur : pas de carte graphique, modèles légers
VIDEO_TIER = os.getenv("RYME_VIDEO_TIER", "auto")   # auto | standard | pro
JOB_TIMEOUT = int(os.getenv("RYME_JOB_TIMEOUT", "3600"))   # secondes max par tâche (une vidéo Pro peut durer longtemps)
PROMPT_MODEL = os.getenv("RYME_PROMPT_MODEL", "")   # modèle qui améliore les descriptions (par défaut : le modèle principal)


def vram_gb() -> float:
    """Mémoire de la carte NVIDIA (Go) ; 0 si introuvable."""
    import shutil
    import subprocess
    exe = shutil.which("nvidia-smi")
    if not exe:
        return 0.0
    try:
        out = subprocess.run([exe, "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10).stdout
        return max(float(x) for x in out.split() if x.replace(".", "", 1).isdigit()) / 1024
    except Exception:
        return 0.0
