"""Télécharge les modèles de création : python -m ryme.media.prefetch [--sans-video]"""
import sys
from . import engine as E


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    todo = [(E.IMAGE_MODEL, None)]
    if "--sans-video" not in argv:
        todo += [(E.VIDEO_BASE, None), (E.VIDEO_MOTION, ["*.json", "*.safetensors"])]
    for repo, pat in todo:
        E.download(repo, pat)
    print("Modeles prets.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
