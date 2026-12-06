"""Crée un fichier audio de narration avec une voix clonée.
Usage : python voix/narrer.py [--voix NOM] [--texte voix/texte_film.txt] [--sortie voix/narration_film.wav] [--vitesse 0.95]"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ryme import voice_clone  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--voix")
    ap.add_argument("--texte", default=str(ROOT / "voix" / "texte_film.txt"))
    ap.add_argument("--sortie", default=str(ROOT / "voix" / "narration_film.wav"))
    ap.add_argument("--vitesse", type=float, default=0.95)
    a = ap.parse_args()
    voices = voice_clone.list_voices()
    if not voices:
        print("Aucun enregistrement dans voix\\references : ajoutez un fichier WAV/MP3 de 10 à 30 secondes (voix seule).")
        return 1
    name = a.voix or voices[0]
    text = Path(a.texte).read_text(encoding="utf-8-sig").strip()
    print(f"Voix : {name} — texte : {len(text)} caractères — création en cours (1 à 3 minutes)…")
    try:
        voice_clone.synthesize(text, a.sortie, name, a.vitesse)
    except voice_clone.VoiceCloneError as e:
        print("ERREUR :", e)
        return 2
    print("Audio créé :", a.sortie)
    return 0


if __name__ == "__main__":
    sys.exit(main())
