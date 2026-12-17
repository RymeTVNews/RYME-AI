"""Moteurs de génération. Les imports lourds (torch, diffusers) sont faits à la demande
afin que l'interface graphique reste utilisable même avant l'installation des modèles."""
from __future__ import annotations

import importlib


class EngineError(RuntimeError):
    """Erreur d'un moteur de génération."""


def has_torch() -> bool:
    return importlib.util.find_spec("torch") is not None


def has_diffusers() -> bool:
    return importlib.util.find_spec("diffusers") is not None


def torch_available_message() -> str:
    if not has_torch():
        return (
            "La bibliothèque PyTorch n'est pas installée. "
            "Lancez l'installateur (install.sh / install.bat) qui installe "
            "automatiquement les dépendances de génération vidéo."
        )
    return ""
