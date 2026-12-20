"""Télécharge les modèles de création : python -m ryme.media.prefetch [--sans-video] [--leger]
Images : SDXL-Turbo (rapide) + SDXL 1.0 (qualité) ; vidéo : Wan 2.1 ; agrandissement : Real-ESRGAN."""
import sys
from . import engine as E


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    leger = "--leger" in argv
    todo = [(E.IMAGE_MODEL, None)]
    if not leger:
        todo.append((E.IMAGE_HQ, None))
    if "--sans-video" not in argv:
        todo.append((E.VIDEO_WAN, E.PATTERNS_ALL))
    failed = []
    for repo, pat in todo:
        try:
            E.download(repo, pat)
        except Exception as e:
            print(f"  ECHEC {repo} : {str(e)[:200]}")
            failed.append(repo)
    if not E.ESRGAN_FILE.is_file():
        try:
            E.download_file(E.ESRGAN_URL, E.ESRGAN_FILE)
        except Exception as e:
            print(f"  ECHEC Real-ESRGAN : {str(e)[:200]} (agrandissement simple utilise a la place)")
    print("Modeles prets." if not failed else "Modeles manquants : " + ", ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
