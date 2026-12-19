"""Diagnostic en ligne de commande : python -m ryme.media.diag_cli [--test]"""
import sys
from . import diagnostic


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    r = diagnostic.report()
    for c in r["checks"]:
        print(("  [OK]       " if c["ok"] else "  [PROBLEME] ") + c["name"] + (" - " + c["detail"] if c["detail"] else ""))
    if "--test" in argv and r["ok"]:
        print("\nCreation d'une petite image de test (1 a 3 minutes la premiere fois)...")
        t = diagnostic.smoke()
        print(("  [OK]       " if t["ok"] else "  [PROBLEME] ") + t["message"] + (" (%s s)" % t["seconds"] if t["seconds"] else ""))
        return 0 if t["ok"] else 1
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
