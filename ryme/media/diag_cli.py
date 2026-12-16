"""Diagnostic en ligne de commande : python -m ryme.media.diag_cli [--test]"""
import sys
from . import diagnostic, pipeline


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    r = diagnostic.report(pipeline.client)
    for c in r["checks"]:
        print(("  [OK]      " if c["ok"] else "  [PROBLEME] ") + c["name"] + (" - " + c["detail"] if c["detail"] else ""))
    if r["log_hint"]:
        print("\nCause probable : " + r["log_hint"])
    if not r["ok"] and r["log_tail"]:
        print("\nDernieres lignes du journal de ComfyUI :\n" + r["log_tail"])
    if "--test" in argv and r["checks"] and r["checks"][0]["ok"]:
        print("\nCreation d'une petite image de test (peut durer 1 a 3 minutes la premiere fois)...")
        t = diagnostic.smoke(pipeline.client)
        print(("  [OK]      " if t["ok"] else "  [PROBLEME] ") + t["message"] + (" (%s s)" % t["seconds"] if t["seconds"] else ""))
        return 0 if t["ok"] else 1
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
