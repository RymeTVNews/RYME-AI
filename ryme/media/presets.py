"""Préréglages d'histoires « Nano Banana ».

Des scénarios prêts à l'emploi : un clic remplit le studio d'histoires avec le
sujet, le style, la transition, la musique et les bruitages recommandés.
"""
from __future__ import annotations

PRESETS: list[dict] = [
    {
        "id": "volcan",
        "name": "Volcan en éruption",
        "emoji": "🌋",
        "topic": "un volcan qui entre en éruption de nuit, avec de la lave incandescente, des nuages de fumée et des projections de roches",
        "n_scenes": 4,
        "style": "epic",
        "transition": "fadeblack",
        "music_mood": "epic",
        "sfx": True,
        "description": "Éruption spectaculaire, ambiance épique et bruitages d'explosion.",
    },
    {
        "id": "espace",
        "name": "Voyage interstellaire",
        "emoji": "🚀",
        "topic": "une fusée qui décolle vers les étoiles, traverse une nébuleuse colorée et atteint une planète lointaine",
        "n_scenes": 4,
        "style": "scifi",
        "transition": "fadeblack",
        "music_mood": "ambient",
        "sfx": True,
        "description": "Aventure spatiale, style sci-fi et ambiance cosmique.",
    },
    {
        "id": "ocean",
        "name": "Océan mystérieux",
        "emoji": "🌊",
        "topic": "un océan au crépuscule, avec des vagues douces, des rayons de lumière sous l'eau et un banc de poissons",
        "n_scenes": 3,
        "style": "nature",
        "transition": "crossfade",
        "music_mood": "calme",
        "sfx": True,
        "description": "Marine apaisante, photo-réaliste, bruitages d'eau.",
    },
    {
        "id": "foret",
        "name": "Forêt enchantée",
        "emoji": "🌲",
        "topic": "une forêt magique au petit matin, avec des fées, des gouttes de lumière et des fleurs lumineuses",
        "n_scenes": 4,
        "style": "fantasy",
        "transition": "crossfade",
        "music_mood": "calme",
        "sfx": False,
        "description": "Fantasy onirique, douceur et lumière féerique.",
    },
    {
        "id": "ville",
        "name": "Course urbaine",
        "emoji": "🏙️",
        "topic": "une voiture de sport filmé en mouvement dans une ville néon la nuit, avec des reflections sur les immeubles",
        "n_scenes": 4,
        "style": "neon",
        "transition": "crossfade",
        "music_mood": "uplifting",
        "sfx": True,
        "description": "Urbain néon, rythme électro et bruitages de moteur.",
    },
    {
        "id": "fleur",
        "name": "Vie d'une fleur",
        "emoji": "🌷",
        "topic": "une fleur qui pousse du bouton à l'éclosion, s'ouvrant lentement sous la rosée du matin",
        "n_scenes": 3,
        "style": "aquarelle",
        "transition": "crossfade",
        "music_mood": "calme",
        "sfx": False,
        "description": "Poétique et délicat, aquarelle et musique douce.",
    },
    {
        "id": "rafting",
        "name": "Descente en rafting",
        "emoji": "🚣",
        "topic": "un raft qui descend une rivière rapide entre des gorges, avec des éclaboussures et des rapides",
        "n_scenes": 4,
        "style": "nature",
        "transition": "crossfade",
        "music_mood": "uplifting",
        "sfx": True,
        "description": "Aventure rivière, photo-réaliste et bruitages d'eau.",
    },
    {
        "id": "robot",
        "name": "Robot explorateur",
        "emoji": "🤖",
        "topic": "un robot explorateur qui se déplace dans un paysage post-apocalyptique, scanne son environnement et continue sa route",
        "n_scenes": 4,
        "style": "scifi",
        "transition": "fadeblack",
        "music_mood": "ambient",
        "sfx": True,
        "description": "Sci-fi mécanique, ambiance et bruitages robotiques.",
    },
]

PRESETS_BY_ID = {p["id"]: p for p in PRESETS}


def get_preset(preset_id: str) -> dict | None:
    return PRESETS_BY_ID.get(preset_id)


def status() -> dict:
    return {"count": len(PRESETS), "ids": [p["id"] for p in PRESETS]}
