"""Transitions avancées entre les scènes d'une histoire, 100% local.

Mots supportés :
  - crossfade   : fondu enchaîné (déjà présent)
  - fadeblack   : fondu au noir (dip to black)
  - fadewhite   : fondu au blanc
  - titlecard   : carte de titre avec le titre de la scène suivante

Les cartes de titre sont rendues avec Pillow (texte sur fond noir).
"""
from __future__ import annotations

import logging

import numpy as np

log = logging.getLogger("ryme.transitions")

TRANSITIONS = ["crossfade", "fadeblack", "fadewhite", "titlecard"]


# ------------------------------------------------------------------ texte
def _load_font(size: int):
    from PIL import ImageFont
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/Library/Fonts/Arial Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/arial.ttf",
    ]
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    try:
        return ImageFont.load_default()
    except Exception:
        return None


def render_card(title: str, subtitle: str = "", height: int = 512, width: int = 768,
                label: str = "RYME AI") -> np.ndarray:
    """Renvoie une image (H, W, 3) uint8 : carte de titre sur fond noir."""
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (width, height), (10, 8, 24))
    draw = ImageDraw.Draw(img)
    # motif décoratif (bandes diagonales discrètes)
    for x in range(-height, width, 80):
        draw.line([(x, 0), (x + height, height)], fill=(24, 18, 50), width=2)

    font_big = _load_font(max(28, height // 14))
    font_mid = _load_font(max(16, height // 28))
    font_small = _load_font(max(12, height // 40))

    def _center(text, font):
        if font is None or not text:
            return 0, 0
        bbox = draw.textbbox((0, 0), text, font=font)
        return (width - (bbox[2] - bbox[0]) // 2, height // 2 - (bbox[3] - bbox[1]) // 2)

    if label and font_small:
        x, y = _center(label, font_small)
        draw.text((x, y - height // 5), label, fill=(150, 140, 200), font=font_small)
    x, y = _center(title, font_big)
    draw.text((x, y), title, fill=(255, 210, 63), font=font_big)
    if subtitle and font_mid:
        x, y = _center(subtitle, font_mid)
        draw.text((x, y + height // 8), subtitle, fill=(200, 200, 230), font=font_mid)
    return np.asarray(img, dtype=np.uint8)


# ------------------------------------------------------------------ helpers
def _fade_toward(frames: np.ndarray, target: np.ndarray, fade: int) -> np.ndarray:
    """Fade les `fade` derniers frames vers `target` (couleur)."""
    tail = frames[-fade:].astype(np.float32)
    out = []
    for i, fr in enumerate(tail):
        t = (i + 1) / fade
        out.append((fr * (1 - t) + target * t).astype(np.uint8))
    return np.stack(out)


def _fade_from(frames: np.ndarray, target: np.ndarray, fade: int) -> np.ndarray:
    """Fade les `fade` premiers frames depuis `target` (couleur)."""
    head = frames[:fade].astype(np.float32)
    out = []
    for i, fr in enumerate(head):
        t = (i + 1) / fade
        out.append((target * (1 - t) + fr * t).astype(np.uint8))
    return np.stack(out)


# ------------------------------------------------------------------ assemblage
def assemble(
    scenes: list[np.ndarray],
    titles: list[str],
    transition: str = "crossfade",
    fade: int = 4,
    card_frames: int = 12,
    intro_title: str = "",
    outro: bool = False,
) -> tuple[np.ndarray, list[int]]:
    """Assemble les clips avec la transition choisie.

    scenes : liste de frames (T, H, W, C) uint8
    titles : titre de chaque scène (utilisé pour les cartes de titre)
    retourne (frames assemblés (T_total, H, W, C), scene_starts) où
    scene_starts[i] est l'indice de frame où commence le contenu de la scène i."""
    if transition not in TRANSITIONS:
        transition = "crossfade"
    if not scenes:
        raise ValueError("aucune scène à assembler")

    h, w = scenes[0].shape[1], scenes[0].shape[2]
    black = np.zeros((h, w, 3), dtype=np.uint8)
    white = np.full((h, w, 3), 255, dtype=np.uint8)

    out: list[np.ndarray] = []
    scene_starts: list[int] = []

    # --- carte d'intro ---
    if intro_title and transition == "titlecard":
        card = render_card(intro_title, subtitle="RYME AI · Nano Banana Studio", height=h, width=w)
        out.extend(_fade_from(np.stack([black] * card_frames), black, fade))
        out.extend(np.stack([card] * card_frames))
        out.extend(_fade_toward(np.stack([card] * card_frames), black, fade))

    # --- première scène ---
    scene_starts.append(len(out))
    out.extend(scenes[0])

    # --- transitions entre scènes ---
    for i in range(1, len(scenes)):
        prev, nxt = scenes[i - 1], scenes[i]
        title = titles[i] if i < len(titles) else f"Scène {i + 1}"
        if transition == "crossfade":
            if fade > 0 and len(prev) >= fade and len(nxt) > fade:
                prev_tail = np.stack(out[-fade:]).astype(np.float32)
                cur_head = nxt[:fade].astype(np.float32)
                for a, b in zip(prev_tail, cur_head):
                    out.append((a * 0.5 + b * 0.5).astype(np.uint8))
                scene_starts.append(len(out))
                out.extend(nxt[fade:])
            else:
                scene_starts.append(len(out))
                out.extend(nxt)
        elif transition in ("fadeblack", "fadewhite"):
            target = black if transition == "fadeblack" else white
            if fade > 0:
                out.extend(prev[:-fade] if len(prev) > fade else [])
                out.extend(_fade_toward(prev, target, fade))
                out.extend(_fade_from(nxt, target, fade))
                scene_starts.append(len(out))
                out.extend(nxt[fade:] if len(nxt) > fade else [])
            else:
                scene_starts.append(len(out))
                out.extend(nxt)
        elif transition == "titlecard":
            if fade > 0:
                out.extend(prev[:-fade] if len(prev) > fade else [])
                out.extend(_fade_toward(prev, black, fade))
            card = render_card(title, subtitle=f"Scène {i + 1}", height=h, width=w)
            out.extend(np.stack([card] * card_frames))
            out.extend(_fade_from(nxt, black, fade) if fade > 0 else [])
            scene_starts.append(len(out))
            out.extend(nxt[fade:] if (fade > 0 and len(nxt) > fade) else nxt)
        else:
            scene_starts.append(len(out))
            out.extend(nxt)

    # --- carte de fin ---
    if outro:
        card = render_card("Fin", subtitle="RYME AI", height=h, width=w)
        if fade > 0:
            out.extend(_fade_toward(np.stack([out[-1]] * fade), black, fade))
        out.extend(np.stack([card] * card_frames))
        out.extend(_fade_toward(np.stack([card] * card_frames), black, fade))

    return np.stack(out), scene_starts
