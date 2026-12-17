"""Nettoyage des anciennes versions : détection, protections, conservation des créations, refus mémorisé."""
import os
import sys
import tempfile
from pathlib import Path

TMP = Path(tempfile.mkdtemp())
os.environ["RYME_DATA_DIR"] = str(TMP / "app" / "data")
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT)]
from ryme_ai import cleanup as C, config  # noqa: E402


def mk(path, files=()):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    for f in files:
        p = path / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x" * 2048)
    return path


def build():
    home = TMP / "home"
    cur = mk(home / "Downloads" / "RYME_AI_Full_version_Banana" / "RYME_AI", ["start.bat", "ryme_ai/main.py"])
    mk(home / "Desktop" / "RYME_AI_LITE", ["LANCER_RYME_AI_LITE.bat", "ryme/main.py", "data/outputs/img1.png", "data/outputs/clip.mp4", "data/models/big.bin"])
    mk(home / "Desktop" / "autres" / "RYME AI COMPACT", ["INSTALLER_RYME_AI_COMPACT.bat", "ComfyUI_windows_portable/ComfyUI/output/a.png", "ComfyUI_windows_portable/ComfyUI/models/m.safetensors"])
    mk(TMP / "D" / "RYME_AI_CPU", ["LANCER_RYME_AI.bat"])
    mk(home / "Documents" / "ryme_notes", ["notes.txt"])          # nom ryme mais pas une version -> ignoré
    mk(home / "Documents" / "Python312" / "ryme_tool", ["a.py"])  # dans un dossier d'outil -> ignoré
    mk(home / "Documents" / "MonProjet", ["ryme_ai/x.py"])         # nom sans « ryme » -> ignoré
    return home, cur, [(home, 1), (home / "Desktop", 3), (home / "Documents", 3), (home / "Downloads", 3), (TMP / "D", 2)]


def test_detection_and_protection():
    home, cur, roots = build()
    names = [c.path.name for c in C.find_candidates(roots, cur)]
    assert sorted(names) == ["RYME AI COMPACT", "RYME_AI_CPU", "RYME_AI_LITE"], names
    # la version en cours et son dossier parent ne sont jamais proposés
    assert C.is_protected(cur, cur) and C.is_protected(cur.parent, cur)
    assert C.is_protected(Path("/"), cur)


def test_run_confirm_preserve_and_remove():
    home, cur, roots = build() if not (TMP / "home").exists() else (TMP / "home", TMP / "home/Downloads/RYME_AI_Full_version_Banana/RYME_AI", [(TMP / "home", 1), (TMP / "home/Desktop", 3), (TMP / "home/Documents", 3), (TMP / "home/Downloads", 3), (TMP / "D", 2)])
    out = []
    # refus : rien n'est supprimé, et on ne redemande pas
    r = C.run(roots=roots, ask=lambda m: "n", out=out.append, current=cur)
    assert len(r["found"]) == 3 and not r["removed"]
    assert (home / "Desktop" / "RYME_AI_LITE").exists()
    assert C.run(roots=roots, ask=lambda m: "o", out=out.append, current=cur)["found"] == []
    # on redemande explicitement, et on accepte
    trashed = []
    r = C.run(roots=roots, reask=True, ask=lambda m: "o", out=out.append, current=cur, recycle=lambda p: trashed.append(p))
    assert len(r["removed"]) == 3 and r["media_moved"] == 3, r
    assert not (home / "Desktop" / "RYME_AI_LITE").exists() and not (TMP / "D" / "RYME_AI_CPU").exists()
    kept = config.OUTPUT_DIR / "anciennes_versions"
    assert (kept / "RYME_AI_LITE" / "img1.png").exists() and (kept / "RYME_AI_LITE" / "clip.mp4").exists()
    assert (kept / "RYME AI COMPACT" / "a.png").exists()
    # intacts : version en cours, dossiers sans rapport
    assert (cur / "start.bat").exists() and (home / "Documents" / "ryme_notes" / "notes.txt").exists()
    assert (home / "Documents" / "MonProjet").exists()
    assert any("Python" in l or "Ollama" in l for l in out)


def test_dry_run_and_empty():
    home = TMP / "home"
    cur = home / "Downloads" / "RYME_AI_Full_version_Banana" / "RYME_AI"
    out = []
    r = C.run(roots=[(home, 1), (home / "Documents", 3)], dry_run=True, out=out.append, current=cur)
    assert r["found"] == [] and "Aucune ancienne version" in out[0]


if __name__ == "__main__":
    test_detection_and_protection()
    test_run_confirm_preserve_and_remove()
    test_dry_run_and_empty()
    print("ok")
