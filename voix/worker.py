"""Clonage de voix local (XTTS-v2). Lancé par RYME AI avec le Python de .venv-voix (jamais importé directement).
Usage : python voix/worker.py --ref voix.wav --lang fr --jobs travaux.json [--vitesse 0.95]
        travaux.json = [{"text": "...", "out": "sortie.wav"}, ...]   (le modèle n'est chargé qu'une fois)
        python voix/worker.py --prechauffer     (télécharge le modèle)"""
import argparse
import json
import os
import sys

MODEL = "tts_models/multilingual/multi-dataset/xtts_v2"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref")
    ap.add_argument("--lang", default="fr")
    ap.add_argument("--jobs")
    ap.add_argument("--vitesse", type=float, default=1.0)
    ap.add_argument("--prechauffer", action="store_true")
    a = ap.parse_args()
    os.environ.setdefault("COQUI_TOS_AGREED", "1")   # la licence est acceptée par l'utilisateur à l'installation
    try:
        import torch
        from TTS.api import TTS
    except ImportError as e:
        print("ERREUR: composants de voix non installés (" + str(e) + "). Lancez INSTALLER_VOIX.bat", file=sys.stderr)
        return 2
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    tts = TTS(MODEL).to(dev)
    if a.prechauffer:
        print("Modèle de voix prêt (" + dev + ")")
        return 0
    if not a.ref or not os.path.isfile(a.ref):
        print("ERREUR: enregistrement de référence introuvable", file=sys.stderr)
        return 3
    with open(a.jobs, encoding="utf-8") as f:
        jobs = json.load(f)
    for j in jobs:
        tts.tts_to_file(text=j["text"], speaker_wav=a.ref, language=a.lang, file_path=j["out"], speed=a.vitesse, split_sentences=True)
        print("OK", j["out"], flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
