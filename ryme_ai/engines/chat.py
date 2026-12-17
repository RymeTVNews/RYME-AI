"""Assistant conversationnel local via Ollama (inspiré Claude : dialogue, réflexion, instructions).

Ollama tourne entièrement sur la machine. Si Ollama n'est pas installé, on le
signale clairement et on propose son install automatique.
"""
from __future__ import annotations

import json

import requests

from .. import config

SYSTEM_PROMPT = (
    "Tu es RYME AI, un assistant IA générative conçu pour fonctionner entièrement "
    "en local sur l'ordinateur de l'utilisateur. Tu es expert en création de vidéos "
    "à partir de texte (prompts), en rédaction de scripts vidéo, en plans de scène, "
    "en effets visuels et en optimisation de prompts. Réponds en français, de manière "
    "claire, concrète et structurée. Quand l'utilisateur veut une vidéo, aide-le à "
    "formuler un prompt précis et, si possible, génère la vidéo demandée."
)


class ChatEngine:
    """Client de l'assistant conversationnel local (Ollama)."""

    def __init__(self, base_url: str = config.OLLAMA_URL, model: str = config.OLLAMA_MODEL):
        self.base_url = base_url.rstrip("/")
        self.model = model

    # ------------------------------------------------------------------
    def available(self) -> bool:
        try:
            r = requests.get(f"{self.base_url}/api/tags", timeout=3)
            return r.status_code == 200
        except Exception:
            return False

    def ollama_installed(self) -> bool:
        return self.available()

    def list_models(self) -> list[str]:
        try:
            r = requests.get(f"{self.base_url}/api/tags", timeout=5)
            if r.status_code == 200:
                return [m.get("name", "") for m in r.json().get("models", [])]
        except Exception:
            pass
        return []

    # ------------------------------------------------------------------
    def chat(self, messages: list[dict], stream: bool = False):
        """Dialogue avec le modèle local. Renvoie le texte complet (stream=False)
        ou un générateur de tokens (stream=True)."""
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": stream,
            "options": {"temperature": 0.7},
            "keep_alive": "3m",  # le modèle se décharge vite : la VRAM sert ensuite aux images et vidéos
        }
        if stream:
            return self._stream(payload)
        r = requests.post(f"{self.base_url}/api/chat", json=payload, timeout=300)
        r.raise_for_status()
        return r.json().get("message", {}).get("content", "")

    def _stream(self, payload):
        with requests.post(f"{self.base_url}/api/chat", json=payload, stream=True, timeout=300) as r:
            r.raise_for_status()
            for line in r.iter_lines(decode_unicode=True):
                if not line:
                    continue
                try:
                    data = json.loads(line)
                except json.JSONDecodeError:
                    continue
                msg = data.get("message", {})
                if msg.get("content"):
                    yield msg["content"]

    # ------------------------------------------------------------------
    def ensure_model(self) -> str | None:
        """Vérifie que le modèle est présent, sinon le télécharge via Ollama."""
        models = self.list_models()
        if any(self.model == m or m.startswith(self.model) for m in models):
            return None
        try:
            r = requests.post(f"{self.base_url}/api/pull", json={"name": self.model}, stream=True, timeout=3600)
            r.raise_for_status()
            return self.model
        except Exception:
            return None
