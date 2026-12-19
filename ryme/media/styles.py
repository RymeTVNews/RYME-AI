"""Styles & effets vidéo « Nano Banana ».

Chaque style est un préréglage qui enrichit le prompt de génération avec des
mots-clés d'ambiance (éclairage, rendu, ambiance…) pour obtenir un rendu plus
réussi. Le style est fusionné au prompt par le moteur de génération.
"""
from __future__ import annotations

# (id, libellé, emoji, mots-clés de style)
STYLES: list[dict] = [
    {
        "id": "cinema",
        "label": "Cinématique",
        "emoji": "🎬",
        "modifier": "cinematic, dramatic lighting, depth of field, film grain, 35mm, ultra detailed",
    },
    {
        "id": "neon",
        "label": "Néon",
        "emoji": "🌃",
        "modifier": "neon lights, glowing, cyberpunk, vibrant colors, rim lighting, reflective",
    },
    {
        "id": "anime",
        "label": "Anime",
        "emoji": "🌸",
        "modifier": "anime style, studio ghibli, cel shading, vibrant, detailed, soft shading",
    },
    {
        "id": "3d",
        "label": "3D",
        "emoji": "🧊",
        "modifier": "3D render, octane render, soft studio lighting, ultra detailed, 4k, volumetric",
    },
    {
        "id": "aquarelle",
        "label": "Aquarelle",
        "emoji": "🎨",
        "modifier": "watercolor painting, soft colors, artistic, hand-painted, delicate brush strokes",
    },
    {
        "id": "retro",
        "label": "Rétro 80's",
        "emoji": "📼",
        "modifier": "retro 80s, synthwave, vintage film, nostalgic, film grain, pastel",
    },
    {
        "id": "nature",
        "label": "Photo-réaliste",
        "emoji": "🌿",
        "modifier": "photorealistic, ultra detailed, natural lighting, sharp focus, professional photography",
    },
    {
        "id": "fantasy",
        "label": "Fantastique",
        "emoji": "✨",
        "modifier": "fantasy, magical, ethereal, dreamy, glowing particles, epic, surreal",
    },
    {
        "id": "horror",
        "label": "Horreur",
        "emoji": "👻",
        "modifier": "horror, dark, eerie, creepy, horror film, dramatic shadows, gothic, tense atmosphere",
    },
    {
        "id": "scifi",
        "label": "Sci-Fi",
        "emoji": "🚀",
        "modifier": "sci-fi, futuristic, space, high tech, cybernetic, sci-fi film, glowing interfaces",
    },
    {
        "id": "oil",
        "label": "Peinture à l'huile",
        "emoji": "🖼️",
        "modifier": "oil painting, classical art, rich brush strokes, textured canvas, Renaissance, warm tones",
    },
    {
        "id": "lego",
        "label": "Lego",
        "emoji": "🧱",
        "modifier": "lego, brick, toy, plastic bricks, colorful 3d brick style, minifigure, playful toy world",
    },
    {
        "id": "noir",
        "label": "Noir & blanc",
        "emoji": "⚫",
        "modifier": "black and white, monochrome, film noir, high contrast, grainy, vintage cinema",
    },
    {
        "id": "steampunk",
        "label": "Steampunk",
        "emoji": "🔧",
        "modifier": "steampunk, brass, vintage machinery, steam, victorian, ornate, warm metallic tones",
    },
    {
        "id": "pixel",
        "label": "Pixel art",
        "emoji": "👾",
        "modifier": "pixel art, 16-bit, retro game, crisp pixels, vibrant limited palette, pixelated",
    },
    {
        "id": "miniature",
        "label": "Miniature",
        "emoji": "🏘️",
        "modifier": "miniature world, tilt-shift, tiny, dollhouse, shallow depth of field, miniature model",
    },
    {
        "id": "pastel",
        "label": "Pastel doux",
        "emoji": "🎀",
        "modifier": "soft pastel colors, dreamy, gentle, soft lighting, kawaii, tender atmosphere, pastel gradient",
    },
]

STYLES_BY_ID = {s["id"]: s for s in STYLES}


def get_style(style_id: str | None) -> dict | None:
    if not style_id:
        return None
    return STYLES_BY_ID.get(style_id)


def apply_style(prompt: str, style_id: str | None) -> tuple[str, str | None]:
    """Fusionne le style au prompt. Renvoie (prompt_amélioré, libellé_style)."""
    style = get_style(style_id)
    if style:
        return f"{prompt}, {style['modifier']}", style["label"]
    return prompt, None
