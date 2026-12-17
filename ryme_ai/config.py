"""Configuration de RYME AI. Tout est local, aucun service externe requis."""
from __future__ import annotations

import os
from pathlib import Path

# --- Dossiers ---
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("RYME_DATA_DIR", BASE_DIR / "data"))
OUTPUT_DIR = Path(os.environ.get("RYME_OUTPUT_DIR", DATA_DIR / "outputs"))
MODEL_DIR = Path(os.environ.get("RYME_MODEL_DIR", DATA_DIR / "models"))
LOG_DIR = DATA_DIR / "logs"

for _d in (DATA_DIR, OUTPUT_DIR, MODEL_DIR, LOG_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# --- Serveur web ---
HOST = os.environ.get("RYME_HOST", "127.0.0.1")
PORT = int(os.environ.get("RYME_PORT", "7860"))

# --- Ollama (assistant conversationnel, 100% local) ---
OLLAMA_URL = os.environ.get("RYME_OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.environ.get("RYME_OLLAMA_MODEL", "llama3.1:8b")

# --- Génération de vidéo (modèles téléchargés automatiquement au 1er lancement) ---
# Pipeline diffusers utilisé pour la génération vidéo par texte (AnimateDiff).
VIDEO_BASE_MODEL = os.environ.get(
    "RYME_VIDEO_BASE",
    "stable-diffusion-v1-5/stable-diffusion-v1-5",
)
VIDEO_MOTION_MODEL = os.environ.get(
    "RYME_VIDEO_MOTION",
    "guoyww/animatediff-motion-adapter-v1-5",
)
VIDEO_FRAMES = int(os.environ.get("RYME_VIDEO_FRAMES", "16"))
VIDEO_STEPS = int(os.environ.get("RYME_VIDEO_STEPS", "20"))
VIDEO_HEIGHT = int(os.environ.get("RYME_VIDEO_HEIGHT", "512"))
VIDEO_WIDTH = int(os.environ.get("RYME_VIDEO_WIDTH", "768"))
VIDEO_FPS = int(os.environ.get("RYME_VIDEO_FPS", "12"))

# --- GPU / mémoire ---
# Si une carte CUDA est détectée, le moteur l'utilise automatiquement.
# CPU offload est activé pour économiser la VRAM des cartes à faible mémoire.
# Ici on peut forcer le device (laisser "auto" pour détection automatique).
DEVICE = os.environ.get("RYME_DEVICE", "auto")  # "auto", "cuda", "cpu"

# --- Image (text-to-image en option) ---
IMAGE_MODEL = os.environ.get(
    "RYME_IMAGE_MODEL",
    "stable-diffusion-v1-5/stable-diffusion-v1-5",
)
IMAGE_STEPS = int(os.environ.get("RYME_IMAGE_STEPS", "25"))
IMAGE_SIZE = int(os.environ.get("RYME_IMAGE_SIZE", "512"))
