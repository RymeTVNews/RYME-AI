"""Interface en ligne de commande de RYME AI."""
from __future__ import annotations

import argparse
import sys

from . import BANNER, __version__, config
from .engines import chat as chat_engine
from .engines import video as video_engine


def _cmd_chat(args):
    engine = chat_engine.ChatEngine()
    if not engine.available():
        print("Ollama n'est pas démarré. L'installateur le configure.")
        return 1
    engine.ensure_model()
    print("RYME AI - mode conversation (tapez 'quit' pour sortir)")
    history = []
    while True:
        try:
            user = input("\nVous : ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if user.lower() in ("quit", "exit", "quitter"):
            break
        history.append({"role": "user", "content": user})
        reply = engine.chat(history, stream=False)
        history.append({"role": "assistant", "content": reply})
        print(f"\nRYME AI : {reply}")
    return 0


def _cmd_video(args):
    if not args.prompt:
        print("Utilisez --prompt 'votre texte'.")
        return 1
    print("Génération vidéo en cours (téléchargement du modèle au 1er lancement)...")
    mp4 = video_engine.generate_video(args.prompt)
    out = config.OUTPUT_DIR / f"ryme_{__version__}.mp4"
    out.write_bytes(mp4)
    print(f"Vidéo générée : {out}")
    return 0


def _cmd_serve(args):
    from .app import run
    run()
    return 0


def _cmd_status(args):
    from .app import app  # noqa: F401
    engine = chat_engine.ChatEngine()
    print(f"RYME AI v{__version__}")
    print(f"Chat (Ollama) : {'prêt' if engine.available() else 'indisponible'}")
    print(f"Modèle chat   : {config.OLLAMA_MODEL}")
    st = video_engine.status()
    print(f"Vidéo         : {'prêt' if st['ready'] else 'non prêt'} - {st['reason']}")
    print(f"Dossier sortie: {config.OUTPUT_DIR}")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="ryme-ai", description="RYME AI - assistant IA local")
    parser.add_argument("--version", action="version", version=f"RYME AI {__version__}")
    sub = parser.add_subparsers(dest="cmd")

    sub.add_parser("chat", help="Mode conversation")
    p_video = sub.add_parser("video", help="Générer une vidéo depuis un texte")
    p_video.add_argument("--prompt", required=False, help="Prompt texte")
    sub.add_parser("serve", help="Lancer l'interface web locale")
    sub.add_parser("status", help="Afficher l'état du système")

    args = parser.parse_args(argv)
    print(BANNER)
    if args.cmd == "chat":
        return _cmd_chat(args)
    if args.cmd == "video":
        return _cmd_video(args)
    if args.cmd == "serve":
        return _cmd_serve(args)
    if args.cmd == "status":
        return _cmd_status(args)
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
