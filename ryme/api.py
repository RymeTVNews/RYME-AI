"""Fonctions du menu latéral (explorateur, recherche, artéfacts, projets, plug-ins). Sans dépendance web."""
import os
import re
from pathlib import Path
from . import config, extract, plugins, tools, studio

PREVIEW_CHARS = 20000
IMG = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
INIT = "# Instructions du projet\n\n- Décrivez ici le projet en 2 ou 3 lignes.\n- Langue des réponses : français.\n- Règles de code ou habitudes à respecter :\n"


def resolve(s, path: str) -> Path:
    return tools._safe(s, path)


def tree(s, path: str = ".") -> dict:
    p = resolve(s, path)
    if not p.is_dir():
        raise ValueError("Ce n'est pas un dossier.")
    hidden = {".git", ".venv", "__pycache__", "node_modules"}
    items = []
    for x in sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
        if x.name in hidden:
            continue
        items.append({"name": x.name, "dir": x.is_dir(), "size": 0 if x.is_dir() else x.stat().st_size})
        if len(items) >= 300:
            break
    rel = os.path.relpath(p, s.root.resolve()).replace("\\", "/")
    return {"path": "" if rel == "." else rel, "entries": items}


def read(s, path: str) -> dict:
    p = resolve(s, path)
    if not p.is_file():
        raise ValueError("Fichier introuvable.")
    ext = p.suffix.lower()
    rel = os.path.relpath(p, s.root.resolve()).replace("\\", "/")
    out = {"name": p.name, "path": rel, "size": p.stat().st_size, "text": None, "kind": "binary", "html": ext in (".html", ".htm")}
    if ext in IMG:
        out["kind"] = "image"
    elif p.stat().st_size < 5_000_000:
        head = p.read_bytes()
        if extract.looks_text(head):
            out["kind"] = "text"
            out["text"] = extract.decode_text(head)[:PREVIEW_CHARS]
    return out


def search_project(s, q: str) -> list:
    q = q.strip()
    if not q:
        return []
    try:
        rx = re.compile(q, re.I)
    except re.error:
        rx = re.compile(re.escape(q), re.I)
    root = s.root.resolve()
    res = []
    for f in tools._walk(root):
        try:
            if os.path.getsize(f) > 1_000_000 or not tools._is_text(f):
                continue
            with open(f, encoding="utf-8", errors="replace") as fh:
                for i, line in enumerate(fh, 1):
                    if rx.search(line):
                        res.append({"path": os.path.relpath(f, root).replace("\\", "/"), "line": i, "text": line.strip()[:200]})
                        if len(res) >= 60:
                            return res
        except OSError:
            continue
    return res


def to_mp4(data: bytes) -> bytes:
    """Convertit une vidéo WebM (enregistrée par le navigateur) en MP4 lisible partout. Nécessite ffmpeg."""
    import subprocess
    import tempfile
    exe = config.ffmpeg_path()
    if not exe:
        raise ValueError("ffmpeg n'est pas installé : le MP4 n'est pas disponible (la vidéo WebM reste téléchargeable).")
    if not data or len(data) > 150_000_000:
        raise ValueError("Vidéo vide ou trop lourde.")
    with tempfile.TemporaryDirectory() as d:
        src, dst = os.path.join(d, "in.webm"), os.path.join(d, "out.mp4")
        with open(src, "wb") as f:
            f.write(data)
        r = subprocess.run([exe, "-y", "-loglevel", "error", "-i", src, "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                            "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:a", "aac", "-movflags", "+faststart", dst],
                           capture_output=True, text=True, timeout=300)
        if r.returncode != 0 or not os.path.exists(dst):
            raise ValueError("La conversion en MP4 a échoué : " + (r.stderr or "")[-200:])
        with open(dst, "rb") as f:
            return f.read()


def creations() -> list:
    return studio.creations()


def search_web(q: str) -> list:
    try:
        from ddgs import DDGS
        return [{"title": x.get("title", ""), "url": x.get("href", ""), "body": x.get("body", "")}
                for x in DDGS().text(q, max_results=8)]
    except Exception as e:
        raise ValueError(f"Recherche web indisponible : {e}")


def _safe_folder(name: str) -> str:
    return re.sub(r"[^\w.\- ]", "_", name.strip())[:60].strip(" .")


def new_project(s, name: str) -> dict:
    n = _safe_folder(name)
    if not n:
        raise ValueError("Nom de projet invalide.")
    d = config.WORKSPACE / "projets" / n
    d.mkdir(parents=True, exist_ok=True)
    mem = d / "RYME.md"
    if not mem.exists():
        mem.write_text(INIT, encoding="utf-8")
    s.root = d.resolve()
    s.artifacts = []
    s.reset()
    return {"message": f"Projet « {n} » prêt : {s.root}\nIl devient le dossier de travail (conversation remise à zéro)."}


def new_file(s, path: str) -> dict:
    p = resolve(s, path)
    if p.exists():
        raise ValueError("Ce fichier existe déjà.")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("", encoding="utf-8")
    tools._track(s, p, "créé")
    rel = os.path.relpath(p, s.root.resolve()).replace("\\", "/")
    return {"message": f"Fichier créé : {rel}", "path": rel}


def artifacts(s) -> list:
    root = s.root.resolve()
    return [dict(a, exists=(root / a["path"]).is_file()) for a in reversed(s.artifacts)]


def plugin_list() -> dict:
    return {"plugins": [{k: v for k, v in p.items() if k != "commands"} |
                        {"commands": [{"name": c["name"], "description": c["description"]} for c in p["commands"]]}
                        for p in plugins.load_all()],
            "dir": str(plugins.user_dir())}


def new_plugin() -> dict:
    d = plugins.create_sample()
    return {"message": f"Plug-in d'exemple créé : {d}\nOuvrez le fichier plugin.json avec le Bloc-notes pour le modifier, puis rouvrez le menu Plug-ins."}
