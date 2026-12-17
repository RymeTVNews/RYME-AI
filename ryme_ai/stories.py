"""Génération d'histoires / séquences en plusieurs clips (100% local).

Pipeline :
  1. le LLM local (Ollama) écrit un script composé de N scènes (JSON),
  2. chaque scène est générée en un clip via le moteur vidéo (AnimateDiff),
  3. les clips sont assemblés avec une transition avancée (fondu enchaîné,
     fondu au noir/blanc, carte de titre),
  4. optionnellement une musique de fond procédurale est générée et mixée
     à la vidéo (via ffmpeg livré avec imageio-ffmpeg).

En cas d'absence d'Ollama ou d'échec du parse, un script de secours
déterministe est généré à partir du sujet.
"""
from __future__ import annotations

import io
import json
import logging
import os
import re
import subprocess
import tempfile

import numpy as np

from . import config
from .engines import chat as chat_engine
from .engines import video as video_engine
from .engines import EngineError
from .music import generate_music
from .soundfx import generate_sfx, detect_sfx, mix_audio
from .styles import apply_style
from .transitions import assemble, TRANSITIONS
from .tts import synthesize as tts_synthesize, status as tts_status

log = logging.getLogger("ryme.stories")

DEFAULT_NEGATIVE = "low quality, blurry, watermark, jitter, flickering"

SCRIPT_PROMPT = """Tu es un scénariste et réalisateur de vidéos générées par IA.
À partir du sujet donné, crée une histoire courte divisée en {n} scènes qui se suivent
logiquement (début, développement, fin). Chaque scène doit être décrite par un prompt
texte-vers-vidéo très visuel, dynamique et précis (mouvements, cadrage, ambiance).

Réponds EXCLUSIVEMENT par un JSON valide, sans texte supplémentaire, de cette forme :
{{"title": "titre de l'histoire", "scenes": [{{"title": "titre de la scène", "prompt": "prompt vidéo détaillé", "description": "résumé court"}}]}}

Sujet : {topic}
Style visuel souhaité : {style}
Nombre de scènes : {n}"""

NARRATION_PROMPT = """Tu es un narrateur pour une vidéo générée par IA.
À partir du sujet et des descriptions de scènes donnés, écris une narration
courte et évocatrice, adaptée à l'image. La narration doit être fluide,
naturelle, et divisée en une phrase par scène (max 15 mots par phrase).

Réponds EXCLUSIVEMENT par un JSON valide, sans texte supplémentaire, de cette forme :
{{"narration": [{{"scene": 1, "text": "phrase de narration pour la scène 1"}}, ...]}}

Sujet : {topic}
Scènes :
{scenes}
"""


def _fallback_script(topic: str, n: int, style_label: str | None) -> dict:
    """Script de secours déterministe si le LLM est indisponible."""
    beats = [
        ("Début", f"Introduction visuelle de : {topic}. Plan large, atmosphère immersive, mouvement lent et majestueux."),
        ("Développement", f"Élément central de : {topic}. Action et mouvement dynamiques, détails riches, caméra active."),
        ("Climax", f"Point culminant de : {topic}. Énergie, intensité visuelle, effets spectaculaires."),
        ("Résolution", f"Conclusion de : {topic}. Résolution apaisée, lumière douce, plan final évocateur."),
        ("Épilogue", f"Clôture poétique de : {topic}. Réflexion, élégance, plan qui s'éloigne."),
        ("Chute", f"Dernière image forte de : {topic}. Moment mémorable, composition soignée."),
    ]
    scenes = []
    for i in range(n):
        title, prompt = beats[i % len(beats)]
        scenes.append({
            "title": f"{title} {i + 1}",
            "prompt": prompt,
            "description": f"Scène {i + 1} de l'histoire sur : {topic}.",
        })
    style_suffix = f" (ambiance : {style_label})" if style_label else ""
    return {"title": f"Histoire : {topic}{style_suffix}", "scenes": scenes}


def _extract_json(text: str) -> dict:
    """Extrait le premier objet JSON valide d'une réponse LLM."""
    text = text.strip()
    text = re.sub(r"```(?:json)?", "", text).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError("aucun JSON trouvé")
    return json.loads(text[start:end + 1])


def get_script(topic: str, n_scenes: int, style_label: str | None) -> tuple[dict, str]:
    """Génère le script (LLM local, avec fallback). Renvoie (script, source)."""
    engine = chat_engine.ChatEngine()
    if engine.available():
        try:
            prompt = SCRIPT_PROMPT.format(
                n=n_scenes, topic=topic, style=style_label or "aucun style spécifique"
            )
            reply = engine.chat(
                [
                    {"role": "system", "content": "Tu es un scénariste expert, tu rends toujours un JSON strictement valide."},
                    {"role": "user", "content": prompt},
                ],
                stream=False,
            )
            script = _extract_json(reply)
            if isinstance(script, dict) and isinstance(script.get("scenes"), list) and script["scenes"]:
                script["scenes"] = script["scenes"][:n_scenes]
                return script, "llm"
        except Exception as exc:
            log.warning("Échec du LLM pour le script (%s) ; script de secours.", exc)
    return _fallback_script(topic, n_scenes, style_label), "fallback"


def _fallback_narration(script: dict, n_scenes: int) -> list[str]:
    """Narration de secours si le LLM est indisponible."""
    scenes = script.get("scenes", [])
    topic = script.get("title", "")
    out = []
    for i in range(n_scenes):
        desc = scenes[i].get("description", "") if i < len(scenes) else f"Scène {i + 1}"
        out.append(f"{topic}. {desc}")
    return out


def get_narration(topic: str, script: dict, n_scenes: int) -> list[str]:
    """Génère une liste de phrases de narration (une par scène)."""
    engine = chat_engine.ChatEngine()
    if engine.available():
        try:
            scenes_block = "\n".join(
                f"{i + 1}. {s.get('description', s.get('title', ''))}"
                for i, s in enumerate(script.get("scenes", []))
            )
            prompt = NARRATION_PROMPT.format(
                topic=topic, scenes=scenes_block
            )
            reply = engine.chat(
                [
                    {"role": "system", "content": "Tu es un narrateur, tu rends toujours un JSON strictement valide."},
                    {"role": "user", "content": prompt},
                ],
                stream=False,
            )
            data = _extract_json(reply)
            items = data.get("narration", [])
            narration = []
            for idx in range(n_scenes):
                text = ""
                for item in items:
                    if item.get("scene") == idx + 1 and item.get("text"):
                        text = item["text"]
                        break
                narration.append(text)
            if any(narration):
                return narration
        except Exception as exc:
            log.warning("Échec du LLM pour la narration (%s) ; narration de secours.", exc)
    return _fallback_narration(script, n_scenes)


def _mux_audio(mp4_bytes: bytes, wav_bytes: bytes) -> bytes:
    """Mixe une piste audio (WAV) à une vidéo MP4 via ffmpeg (imageio-ffmpeg)."""
    import imageio_ffmpeg

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as vf:
        vf.write(mp4_bytes)
        vpath = vf.name
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as af:
        af.write(wav_bytes)
        apath = af.name
    out_path = tempfile.NamedTemporaryFile(suffix=".mp4", delete=False).name
    try:
        subprocess.run(
            [ffmpeg, "-y", "-i", vpath, "-i", apath,
             "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-shortest", out_path],
            check=True, capture_output=True,
        )
        return open(out_path, "rb").read()
    finally:
        for p in (vpath, apath, out_path):
            try:
                os.unlink(p)
            except OSError:
                pass


def _frame_to_png(frame_np: np.ndarray) -> bytes:
    """Encode une frame (H, W, C) uint8 en PNG (pour les vignettes du storyboard)."""
    from PIL import Image

    img = Image.fromarray(frame_np)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def generate_story(
    topic: str,
    n_scenes: int = 3,
    style: str | None = None,
    frames_per_scene: int | None = None,
    steps: int | None = None,
    transition: str = "crossfade",
    music: bool = False,
    music_mood: str = "ambient",
    sfx: bool = False,
    music_volume: float = 0.5,
    sfx_volume: float = 0.9,
    narration: bool = False,
    narration_voice: str = "fr",
    narration_rate: int = 160,
    narration_volume: float = 1.0,
    fade: int = 4,
    card_frames: int = 12,
    progress_cb=None,
) -> dict:
    """Génère une histoire complète (N scènes) en une vidéo finale.

    Renvoie un dict avec les bytes mp4, le titre, la source du script,
    les infos par scène, et les paramètres audio/transition."""
    if not topic.strip():
        raise EngineError("Le sujet de l'histoire est vide.")
    if transition not in TRANSITIONS:
        transition = "crossfade"
    n_scenes = max(1, min(6, n_scenes))
    frames_per_scene = frames_per_scene or max(8, config.VIDEO_FRAMES // 2)

    style_obj_label = None
    if style:
        from .styles import get_style
        s = get_style(style)
        style_obj_label = s["label"] if s else None

    # 1) script
    script, source = get_script(topic.strip(), n_scenes, style_obj_label)
    log.info("Script (%s) : %d scènes — %s", source, len(script["scenes"]), script.get("title"))

    # 2) clips par scène
    all_frames: list[np.ndarray] = []
    titles = []
    scene_infos = []
    total = len(script["scenes"])
    for idx, scene in enumerate(script["scenes"]):
        raw_prompt = scene.get("prompt") or scene.get("description") or topic
        enhanced, slabel = apply_style(raw_prompt, style)
        log.info("Génération scène %d/%d : %s", idx + 1, total, scene.get("title"))

        def _cb(p, _idx=idx):
            if progress_cb:
                try:
                    progress_cb((_idx + p) / total)
                except Exception:
                    pass

        frames_np, fps = video_engine.generate_frames(
            prompt=enhanced,
            negative_prompt=DEFAULT_NEGATIVE,
            frames=frames_per_scene,
            steps=steps,
            progress_cb=_cb,
            seed=42 + idx,
        )
        all_frames.append(frames_np)
        titles.append(scene.get("title", f"Scène {idx + 1}"))
        scene_infos.append({
            "index": idx,
            "title": scene.get("title", f"Scène {idx + 1}"),
            "description": scene.get("description", ""),
            "prompt": enhanced,
            "style": slabel,
            "thumbnail": _frame_to_png(frames_np[0]),
        })

    # 3) assemblage avec transition avancée (renvoie aussi les positions de scène)
    combined, scene_starts = assemble(
        all_frames,
        titles,
        transition=transition,
        fade=fade,
        card_frames=card_frames,
        intro_title=script.get("title", ""),
        outro=True,
    )
    mp4 = video_engine.encode_mp4(combined, fps)

    # 4) audio : musique + bruitages + narration (voix), synchronisés et mélangés
    audio_info = None
    duration = combined.shape[0] / fps
    if music or sfx or narration:
        try:
            # musique de fond
            music_wav = generate_music(duration, music_mood) if music else None
            # bruitages synchronisés au début de chaque scène
            sfx_events: list[tuple[float, bytes]] = []
            sfx_count = 0
            if sfx:
                for i, scene_info in enumerate(scene_infos):
                    types = detect_sfx(scene_info["prompt"])
                    base_time = scene_starts[i] / fps
                    for j, sfx_type in enumerate(types):
                        wav = generate_sfx(sfx_type, 1.0)
                        sfx_events.append((base_time + j * 0.3, wav))
                        sfx_count += 1
            # narration : script + synthèse vocale, placée au début de chaque scène
            voice_events: list[tuple[float, bytes]] = []
            narration_lines: list[str] = []
            narration_ok = False
            if narration:
                if tts_status().get("available"):
                    narration_lines = get_narration(topic.strip(), script, n_scenes)
                    for i, line in enumerate(narration_lines):
                        if not line.strip():
                            continue
                        voice_wav = tts_synthesize(
                            line, voice=narration_voice, rate=narration_rate,
                        )
                        if voice_wav:
                            base_time = scene_starts[i] / fps
                            voice_events.append((base_time, voice_wav))
                            narration_ok = True
                else:
                    log.warning("TTS indisponible ; narration désactivée.")
            wav = mix_audio(
                duration, music_wav, sfx_events,
                music_volume=music_volume, sfx_volume=sfx_volume,
                voice_events=voice_events, voice_volume=narration_volume,
            )
            mp4 = _mux_audio(mp4, wav)
            audio_info = {
                "music": bool(music),
                "mood": music_mood if music else None,
                "sfx": bool(sfx),
                "sfx_count": sfx_count,
                "music_volume": music_volume,
                "sfx_volume": sfx_volume,
                "narration": bool(narration),
                "narration_voice": narration_voice if narration else None,
                "narration_lines": narration_lines if narration else [],
                "narration_ok": narration_ok,
                "duration": round(duration, 2),
                "mixed": True,
            }
            log.info(
                "Audio mixé : musique=%s, bruitages=%d, narration=%s.",
                bool(music), sfx_count, narration_ok,
            )
        except Exception as exc:
            log.warning("Échec du mixage audio (%s) ; vidéo sans son.", exc)
            audio_info = {"mixed": False, "reason": str(exc)}

    return {
        "mp4": mp4,
        "title": script.get("title", "Histoire"),
        "source": source,
        "fps": fps,
        "transition": transition,
        "audio": audio_info,
        "scenes": scene_infos,
    }
