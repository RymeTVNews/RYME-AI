"""Améliore une description avec le modèle de texte local (Ollama), puis libère la mémoire de la carte."""
import re
from .. import config
from . import http

SYSTEM = {
    "image": ("You write prompts for a text-to-image model. Rewrite the user's idea as ONE vivid English prompt (40-70 words): subject, setting, "
              "lighting, camera/lens, mood, style, fine details. Output only the prompt, nothing else."),
    "video": ("You write prompts for a text-to-video model. Rewrite the user's idea as ONE English prompt (50-90 words) describing the subject, "
              "the motion over time, the camera movement, lighting and style, in present tense. Output only the prompt, nothing else."),
    "edit": ("You write instructions for an image-editing model. Rewrite the user's request as ONE short, precise English instruction "
             "saying what to change and what to keep. Output only the instruction, nothing else."),
}


def _clean(t: str) -> str:
    t = re.sub(r"<think>.*?</think>", "", t, flags=re.S)
    t = t.strip().strip('"').strip()
    return re.sub(r"^(prompt|instruction)\s*:\s*", "", t, flags=re.I)


def chat(system: str, user: str, model=None, tokens=400, timeout=120) -> str:
    model = model or config.PROMPT_MODEL or config.MODEL
    r = http.post_json(config.OLLAMA_URL + "/api/chat", {
        "model": model, "stream": False, "keep_alive": config.KEEP_ALIVE, "think": False,
        "options": {"num_predict": tokens, "temperature": 0.7, "num_ctx": 4096},
        "messages": [{"role": "system", "content": system + " /no_think"}, {"role": "user", "content": user + " /no_think"}]}, timeout=timeout)
    return _clean((r.get("message") or {}).get("content", ""))


def enhance(kind: str, text: str) -> str:
    """Renvoie la description anglaise améliorée ; en cas d'échec, le texte d'origine."""
    text = " ".join(text.split())[:1200]
    try:
        out = chat(SYSTEM[kind], text)
        return out[:1500] if len(out) > 15 else text
    except Exception:
        return text


def release_gpu():
    """Décharge le modèle de texte pour laisser toute la VRAM à la création d'images/vidéos."""
    for m in {config.PROMPT_MODEL or config.MODEL, config.MODEL, config.FAST_MODEL}:
        try:
            http.post_json(config.OLLAMA_URL + "/api/generate", {"model": m, "keep_alive": 0}, timeout=20)
        except Exception:
            pass
