"""Désinstalle les anciennes versions de RYME AI (LITE, Compact, CPU, ComfyUI, ancien installateur…)
en gardant les outils utiles (Python, Git, FFmpeg, Ollama et ses modèles, pilote NVIDIA, Visual C++, 7-Zip, caches de modèles).

Sécurités :
  - la version qui tourne (ce dossier) n'est jamais touchée, ni son dossier parent ;
  - seules les dossiers dont le nom contient « ryme » ET qui contiennent des fichiers RYME AI sont concernés ;
  - la liste est montrée et une confirmation est demandée (sauf --yes) ;
  - les images / vidéos / sons déjà créés sont déplacés dans data/outputs/anciennes_versions avant suppression ;
  - suppression vers la Corbeille de Windows (récupérable tant qu'elle n'est pas vidée).
Usage : python -m ryme_ai.cleanup [--yes] [--dry-run] [--reask]
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from . import config

log = logging.getLogger("ryme.cleanup")
IS_WIN = sys.platform.startswith("win")

MEDIA_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".mp4", ".webm", ".mov", ".mkv", ".wav", ".mp3", ".pdf", ".svg", ".srt"}
OUTPUT_DIRS = ["data/outputs", "data/output", "outputs", "output", "workspace", "media", "studio", "data/studio",
               "ComfyUI_windows_portable/ComfyUI/output", "ComfyUI/output"]
SKIP_NAMES = {"windows", "$recycle.bin", "system volume information", "node_modules", ".git", "site-packages",
              "__pycache__", "appdata", "$windows.~bt", "recovery", "perflogs", "msocache", "ollama", "python", "ffmpeg"}
CHILD_MARKERS = {"comfyui_windows_portable", "legacy-v1", "voix", "launcher", "start.bat", "install.bat",
                 "requirements.txt", ".venv", "ryme", "ryme_ai", "pyproject.toml"}
KEPT_TOOLS = ["Python", "Git", "FFmpeg", "Ollama et ses modèles de chat", "Pilote NVIDIA / CUDA", "Visual C++",
              "7-Zip", "caches de modèles (Hugging Face, pip)"]


@dataclass
class Candidate:
    path: Path
    size: int = 0
    reason: str = ""
    media_moved: int = 0

    @property
    def size_txt(self) -> str:
        gb = self.size / 1024 ** 3
        return f"{gb:.1f} Go" if gb >= 1 else f"{self.size / 1024 ** 2:.0f} Mo"


# ---------------------------------------------------------------- détection
def current_dir() -> Path:
    return config.BASE_DIR.resolve()


def _inside(a: Path, b: Path) -> bool:
    """a est b ou est dans b."""
    return a == b or b in a.parents


def is_protected(path: Path, current: Path | None = None) -> bool:
    """Dossiers qu'on ne supprime jamais : la version en cours, ses parents, nos données et modèles."""
    cur = current or current_dir()
    try:
        p = path.resolve()
    except OSError:
        return True
    if _inside(cur, p):  # p est la version en cours ou l'un de ses dossiers parents
        return True
    if _inside(p, cur):
        return True
    for keep in (config.DATA_DIR, config.OUTPUT_DIR, config.MODEL_DIR):
        k = Path(keep).resolve()
        if _inside(k, p) or _inside(p, k):
            return True
    if len(p.parts) <= 2:  # racine d'un disque
        return True
    return False


def looks_like_ryme(path: Path) -> str:
    """Raison pour laquelle ce dossier est une version de RYME AI ('' sinon)."""
    if "ryme" not in path.name.casefold():
        return ""
    try:
        children = [c.name.casefold() for c in os.scandir(path)]
    except OSError:
        return ""
    hit = [c for c in children if "ryme" in c or c in CHILD_MARKERS]
    return ("contient " + ", ".join(sorted(hit)[:3])) if hit else ""


def dir_size(path: Path, cap: int = 300_000) -> int:
    total, n = 0, 0
    for root, _dirs, files in os.walk(path, onerror=lambda e: None):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
            n += 1
            if n >= cap:
                return total
    return total


def default_roots() -> list[tuple[Path, int]]:
    roots: list[tuple[Path, int]] = []
    home = Path.home()
    for sub in ("", "Desktop", "Bureau", "Documents", "Downloads", "Téléchargements", "OneDrive",
                "OneDrive/Desktop", "OneDrive/Documents", "OneDrive/Bureau"):
        roots.append((home / sub, 1 if sub == "" else 3))
    for env in ("LOCALAPPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMDATA"):
        v = os.environ.get(env)
        if v:
            roots.append((Path(v) / "Programs" if env == "LOCALAPPDATA" else Path(v), 2))
    if IS_WIN:
        import ctypes
        mask = ctypes.windll.kernel32.GetLogicalDrives()
        for i in range(26):
            if mask & (1 << i):
                drv = f"{chr(65 + i)}:\\"
                if ctypes.windll.kernel32.GetDriveTypeW(drv) == 3:  # disque fixe
                    roots.append((Path(drv), 2))
    return roots


def find_candidates(roots: list[tuple[Path, int]] | None = None, current: Path | None = None) -> list[Candidate]:
    seen: set[Path] = set()
    out: list[Candidate] = []

    def visit(p: Path, depth: int) -> None:
        try:
            rp = p.resolve()
        except OSError:
            return
        if rp in seen or not p.is_dir():
            return
        seen.add(rp)
        why = looks_like_ryme(p)
        if why and not is_protected(p, current):
            out.append(Candidate(rp, 0, why))
            return  # on ne descend pas dans une version trouvée
        if depth <= 0:
            return
        try:
            subs = [e for e in os.scandir(p) if e.is_dir(follow_symlinks=False)]
        except OSError:
            return
        for e in subs:
            n = e.name.casefold()
            if n in SKIP_NAMES or n.startswith(".") or n.startswith("$"):
                continue
            visit(Path(e.path), depth - 1)

    for root, depth in (roots if roots is not None else default_roots()):
        if root.is_dir():
            # le dossier racine lui-même ne compte pas, seulement ses sous-dossiers
            try:
                for e in os.scandir(root):
                    n = e.name.casefold()
                    if e.is_dir(follow_symlinks=False) and n not in SKIP_NAMES and not n.startswith((".", "$")):
                        visit(Path(e.path), depth - 1)
            except OSError:
                pass
    for c in out:
        c.size = dir_size(c.path)
    return sorted(out, key=lambda c: str(c.path).casefold())


# ---------------------------------------------------------------- actions
def preserve_creations(c: Candidate, dest_root: Path | None = None) -> int:
    """Déplace les images/vidéos/sons déjà créés vers data/outputs/anciennes_versions/<dossier>."""
    dest = (dest_root or config.OUTPUT_DIR / "anciennes_versions") / c.path.name
    moved = 0
    for rel in OUTPUT_DIRS:
        d = c.path / rel
        if not d.is_dir():
            continue
        for root, dirs, files in os.walk(d):
            dirs[:] = [x for x in dirs if x.casefold() not in {"models", "custom_nodes", ".venv", "temp"}]
            for f in files:
                if Path(f).suffix.casefold() not in MEDIA_EXT:
                    continue
                src = Path(root) / f
                target = dest / src.name
                i = 1
                while target.exists():
                    target = dest / f"{src.stem}_{i}{src.suffix}"
                    i += 1
                try:
                    dest.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(src), str(target))
                    moved += 1
                except OSError as exc:
                    log.warning("Non conservé %s : %s", src, exc)
    c.media_moved = moved
    return moved


def _recycle_windows(path: Path) -> bool:
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCT(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                    ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]
    op = SHFILEOPSTRUCT()
    op.wFunc = 3  # FO_DELETE
    op.pFrom = str(path) + "\0\0"
    op.fFlags = 0x0040 | 0x0010 | 0x0004 | 0x0400  # ALLOWUNDO | NOCONFIRMATION | SILENT | NOERRORUI
    return ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) == 0 and not path.exists()


def _rmtree_force(path: Path) -> None:
    def onerr(func, p, _exc):
        try:
            os.chmod(p, 0o700)
            func(p)
        except OSError:
            pass
    p = str(path)
    if IS_WIN and not p.startswith("\\\\?\\"):
        p = "\\\\?\\" + p  # chemins de plus de 260 caractères
    shutil.rmtree(p, onerror=onerr)


def remove_dir(path: Path, recycle=None) -> bool:
    """Envoie à la Corbeille si possible (récupérable), sinon supprime. Renvoie True si le dossier a disparu."""
    try:
        if recycle is not None:
            recycle(path)
        elif IS_WIN:
            _recycle_windows(path)
        if path.exists():
            _rmtree_force(path)
    except Exception as exc:  # pragma: no cover
        log.warning("Suppression de %s : %s", path, exc)
    return not path.exists()


def _powershell_json(script: str):
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True, timeout=60)
        data = json.loads(r.stdout) if r.stdout.strip() else []
        return data if isinstance(data, list) else [data]
    except Exception:
        return []


def stop_processes(paths: list[Path]) -> int:
    """Arrête les programmes lancés depuis une ancienne version (serveurs, ComfyUI…)."""
    if not IS_WIN:
        return 0
    keys = [str(p).casefold() for p in paths]
    procs = _powershell_json("Get-CimInstance Win32_Process | Select-Object ProcessId,ExecutablePath,CommandLine | ConvertTo-Json")
    n = 0
    for pr in procs:
        txt = ((pr.get("ExecutablePath") or "") + " " + (pr.get("CommandLine") or "")).casefold()
        if pr.get("ProcessId") != os.getpid() and any(k in txt for k in keys):
            subprocess.run(["taskkill", "/PID", str(pr["ProcessId"]), "/T", "/F"], capture_output=True)
            n += 1
    return n


def uninstall_registered() -> list[str]:
    """Désinstalle les anciennes versions installées par un installateur Windows (msi/exe « RYME »)."""
    done: list[str] = []
    if not IS_WIN:
        return done
    import winreg
    bases = [(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
             (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
             (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall")]
    for hive, sub in bases:
        try:
            k = winreg.OpenKey(hive, sub)
        except OSError:
            continue
        for i in range(winreg.QueryInfoKey(k)[0]):
            try:
                name = winreg.EnumKey(k, i)
                with winreg.OpenKey(k, name) as e:
                    disp = winreg.QueryValueEx(e, "DisplayName")[0]
                    if "ryme" not in str(disp).casefold():
                        continue
                    try:
                        cmd = winreg.QueryValueEx(e, "QuietUninstallString")[0]
                    except OSError:
                        cmd = winreg.QueryValueEx(e, "UninstallString")[0]
                if name.startswith("{"):
                    cmd = f"msiexec /x {name} /qn /norestart"
                subprocess.run(cmd, shell=True, timeout=600)
                done.append(str(disp))
            except Exception:
                continue
    return done


def remove_shortcuts_and_tasks() -> int:
    """Raccourcis (Bureau, menu Démarrer, démarrage automatique) et tâches planifiées nommés RYME."""
    n = 0
    if not IS_WIN:
        return n
    dirs = []
    for env, sub in (("USERPROFILE", "Desktop"), ("PUBLIC", "Desktop"), ("APPDATA", r"Microsoft\Windows\Start Menu\Programs"),
                     ("PROGRAMDATA", r"Microsoft\Windows\Start Menu\Programs"),
                     ("APPDATA", r"Microsoft\Windows\Start Menu\Programs\Startup")):
        if os.environ.get(env):
            dirs.append(Path(os.environ[env]) / sub)
    dirs.append(Path(os.environ.get("USERPROFILE", "")) / "OneDrive" / "Desktop")
    for d in dirs:
        if d.is_dir():
            for root, _dn, files in os.walk(d):
                for f in files:
                    if "ryme" in f.casefold() and f.casefold().endswith((".lnk", ".url")):
                        try:
                            os.remove(os.path.join(root, f))
                            n += 1
                        except OSError:
                            pass
    out = subprocess.run(["schtasks", "/query", "/fo", "csv", "/nh"], capture_output=True, text=True).stdout
    for line in out.splitlines():
        name = line.split('","')[0].strip('"')
        if "ryme" in name.casefold():
            subprocess.run(["schtasks", "/delete", "/tn", name, "/f"], capture_output=True)
            n += 1
    return n


# ---------------------------------------------------------------- mémoire des refus
def _declined_file() -> Path:
    return config.DATA_DIR / "cleanup_declined.json"


def load_declined() -> set[str]:
    try:
        return set(json.loads(_declined_file().read_text(encoding="utf-8")))
    except Exception:
        return set()


def save_declined(paths: set[str]) -> None:
    _declined_file().write_text(json.dumps(sorted(paths), ensure_ascii=False), encoding="utf-8")


# ---------------------------------------------------------------- programme
def run(yes: bool = False, dry_run: bool = False, reask: bool = False, roots=None, ask=input, recycle=None, out=print, current=None) -> dict:
    cands = find_candidates(roots, current)
    declined = set() if reask else load_declined()
    cands = [c for c in cands if str(c.path) not in declined]
    res = {"found": [str(c.path) for c in cands], "removed": [], "kept": [], "media_moved": 0}
    if not cands:
        out("[RYME AI] Aucune ancienne version de RYME AI à désinstaller.")
        return res
    out("")
    out("[RYME AI] Anciennes versions de RYME AI trouvées sur cet ordinateur :")
    for c in cands:
        out(f"   - {c.path}   ({c.size_txt}; {c.reason})")
    out("   Seront conservés : " + ", ".join(KEPT_TOOLS) + ".")
    out("   Vos images/vidéos déjà créées seront déplacées dans : " + str(config.OUTPUT_DIR / "anciennes_versions"))
    out("   Les dossiers vont dans la Corbeille de Windows (récupérables).")
    if dry_run:
        return res
    if not yes:
        try:
            ans = ask("\nDésinstaller ces anciennes versions maintenant ? (o = oui / n = non) : ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            ans = "n"
        if ans not in ("o", "oui", "y", "yes"):
            save_declined(declined | {str(c.path) for c in cands})
            out("[RYME AI] Anciennes versions conservées (je ne redemanderai pas ; nettoyer_anciennes_versions.bat pour réessayer).")
            return res
    stopped = stop_processes([c.path for c in cands])
    if stopped:
        out(f"[RYME AI] {stopped} programme(s) de l'ancienne version arrêté(s).")
    for u in uninstall_registered():
        out(f"[RYME AI] Désinstallé : {u}")
    for c in cands:
        res["media_moved"] += preserve_creations(c)
        ok = remove_dir(c.path, recycle)
        (res["removed"] if ok else res["kept"]).append(str(c.path))
        out(("   [OK] supprimé : " if ok else "   [!] non supprimé (fichier ouvert ?) : ") + str(c.path))
    n = remove_shortcuts_and_tasks()
    if n:
        out(f"[RYME AI] {n} ancien(s) raccourci(s)/tâche(s) supprimé(s).")
        sc = config.BASE_DIR / "create_shortcut.ps1"
        if IS_WIN and sc.exists():
            subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(sc)], capture_output=True)
    if res["media_moved"]:
        out(f"[RYME AI] {res['media_moved']} image(s)/vidéo(s) conservée(s) dans data\\outputs\\anciennes_versions.")
    (config.LOG_DIR / "cleanup.log").open("a", encoding="utf-8").write(json.dumps(res, ensure_ascii=False) + "\n")
    return res


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    run(yes="--yes" in argv, dry_run="--dry-run" in argv, reask="--reask" in argv)
    return 0


if __name__ == "__main__":
    sys.exit(main())
