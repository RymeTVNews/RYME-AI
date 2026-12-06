"""Description d'images via un petit modèle de vision Ollama (optionnel)."""
import base64
import httpx
from . import config


def describe(data: bytes) -> str:
    try:
        tags = httpx.get(f"{config.OLLAMA_URL}/api/tags", timeout=10).json().get("models", [])
    except Exception:
        return "(Ollama injoignable : image non décrite.)"
    v = config.VISION_MODEL
    if not any(m.get("name", "") == v or m.get("name", "").startswith(v + ":") for m in tags):
        return (f"(Aucun modèle de vision installé, l'image n'est pas décrite. "
                f"Pour l'activer, ouvrez cmd et tapez : ollama pull {v})")
    try:
        r = httpx.post(f"{config.OLLAMA_URL}/api/chat", timeout=900, json={
            "model": v, "stream": False, "options": {"num_ctx": 2048},
            "messages": [{"role": "user", "images": [base64.b64encode(data).decode()],
                          "content": "Describe this image in detail. If it contains text, transcribe it."}]})
        r.raise_for_status()
        return "Description automatique de l'image (en anglais) :\n" + r.json()["message"]["content"].strip()
    except Exception as e:
        return f"(Description de l'image impossible : {e})"
