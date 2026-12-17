"""RYME AI - Lanceur d'installation en un clic.

Ce lanceur est compilé en exécutable autonome (PyInstaller). Au premier
démarrage il :
  1. extrait l'application dans un dossier de runtime,
  2. crée un environnement Python local (.venv),
  3. installe les dépendances (moteur de conversation + génération vidéo),
  4. lance l'interface locale.

100% local : aucune donnée n'est envoyée vers l'extérieur.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import sysconfig
import tempfile
from pathlib import Path

APP_NAME = "RYME AI"
RUNTIME_DIR = Path(sys.executable).resolve().parent.parent / "RYME_AI_runtime"


def log(msg: str) -> None:
    print(f"[{APP_NAME}] {msg}", flush=True)


def bundle_root() -> Path:
    """Dossier où PyInstaller a extrait les fichiers bundles (_MEIPASS) ou le code source."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent.parent


def ensure_runtime() -> Path:
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    src = bundle_root() / "ryme_ai"
    dst = RUNTIME_DIR / "ryme_ai"
    req_src = bundle_root() / "requirements.txt"
    req_dst = RUNTIME_DIR / "requirements.txt"
    if src.exists():
        shutil.copytree(src, dst, dirs_exist_ok=True)
    if req_src.exists():
        shutil.copyfile(req_src, req_dst)
    return RUNTIME_DIR


def ensure_venv(runtime: Path) -> Path:
    venv = runtime / ".venv"
    if venv.exists():
        return venv
    log("Création de l'environnement Python local…")
    # Si l'exécutable est compil é (frozen), sys.executable est l'app elle-même :
    # on doit utiliser un Python système réel pour créer le venv.
    if getattr(sys, "frozen", False):
        base_py = None
        for cand in ("python3", "python", "py"):
            found = shutil.which(cand)
            if found:
                base_py = found
                break
    else:
        base_py = sys.executable
    if base_py is None:
        log("Python système introuvable. Installez Python 3 pour continuer.")
        raise SystemExit(1)
    subprocess.run([base_py, "-m", "venv", str(venv)], check=True)
    return venv


def install_deps(venv: Path) -> None:
    py = venv / "Scripts" / "python.exe" if os.name == "nt" else venv / "bin" / "python"
    req = venv.parent / "requirements.txt"
    if req.exists():
        log("Installation des dépendances de génération (conversation + vidéo)…")
        subprocess.run([str(py), "-m", "pip", "install", "--upgrade", "pip"], check=False)
        subprocess.run([str(py), "-m", "pip", "install", "-r", str(req)], check=True)


def launch(venv: Path) -> int:
    py = venv / "Scripts" / "python.exe" if os.name == "nt" else venv / "bin" / "python"
    runtime = venv.parent
    log("Démarrage de l'interface locale… ouvrez le navigateur sur l'adresse indiquée.")
    env = dict(os.environ)
    env["PYTHONPATH"] = str(runtime) + os.pathsep + env.get("PYTHONPATH", "")
    return subprocess.call([str(py), "-m", "ryme_ai", "serve"], cwd=str(runtime), env=env)


def main() -> int:
    log("Démarrage de l'installateur/lanceur " + APP_NAME)
    runtime = ensure_runtime()
    venv = ensure_venv(runtime)
    install_deps(venv)
    return launch(venv)


if __name__ == "__main__":
    raise SystemExit(main())
