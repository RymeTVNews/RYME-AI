"""Du texte à un film : le modèle de texte écrit les plans, puis chaque plan devient image + vidéo + voix off."""
import json
import re
from . import enhance

PLAN_SYSTEM = ("You are a film director. Turn the user's idea into a short storyboard. Reply ONLY with JSON: "
               '{"title": "...", "scenes": [{"prompt": "...", "narration": "..."}]}. '
               "Each scene.prompt is an English description of ONE shot for a video model (subject, motion, camera, light, style), 35-60 words. "
               "Keep the same characters, place and visual style in every shot. "
               "Each scene.narration is ONE short sentence of voice-over, in {lang}, max 20 words, describing what is seen. "
               "Exactly {n} scenes.")


def _extract(text: str):
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    a, b = text.find("{"), text.rfind("}")
    if a < 0 or b <= a:
        return None
    try:
        return json.loads(text[a:b + 1])
    except ValueError:
        return None


def _fallback(idea, n):
    base = " ".join(idea.split())[:300]
    shots = ["wide establishing shot", "medium shot with slow camera push-in", "close-up of the main subject", "final wide shot at golden hour",
             "low-angle dramatic shot", "aerial view"]
    return [{"prompt": f"{base}, {shots[i % len(shots)]}, cinematic lighting, highly detailed", "narration": ""} for i in range(n)]


def plan(idea: str, n: int = 4, lang: str = "French") -> dict:
    n = max(1, min(8, int(n)))
    idea = " ".join(idea.split())[:1500]
    try:
        raw = enhance.chat(PLAN_SYSTEM.replace("{n}", str(n)).replace("{lang}", lang), idea, tokens=1400, timeout=180)
        d = _extract(raw)
        scenes = []
        for s in (d or {}).get("scenes", []):
            if isinstance(s, dict) and str(s.get("prompt", "")).strip():
                scenes.append({"prompt": str(s["prompt"]).strip()[:900], "narration": str(s.get("narration", "")).strip()[:300]})
        if scenes:
            return {"title": str((d or {}).get("title", ""))[:100] or idea[:60], "scenes": scenes[:n]}
    except Exception:
        pass
    return {"title": idea[:60], "scenes": _fallback(idea, n)}
