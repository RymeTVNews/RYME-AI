"""Outils de RYME AI. Chaque outil reçoit la session (s) et renvoie du texte.
Niveaux d'autorisation : never = libre, edit = demande sauf mode auto, always = demande toujours."""
import fnmatch
import ipaddress
import os
import re
import subprocess
import sys
import tempfile
from urllib.parse import urlparse
import httpx
from . import config, extract, studio

SKIP_DIRS = {".git", ".venv", "node_modules", "__pycache__", ".idea", ".vscode", "ComfyUI_windows_portable", "uploads_ryme"}


def _safe(s, rel):
    root = s.root.resolve()
    p = (root / (rel or ".")).resolve()
    if p != root and root not in p.parents:
        raise ValueError("Chemin hors du dossier de travail : interdit.")
    return p


def _is_text(p) -> bool:
    try:
        with open(p, "rb") as f:
            return extract.looks_text(f.read(4096))
    except OSError:
        return False


def _walk(root):
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for f in files:
            yield os.path.join(d, f)


def _track(s, p, action):
    rel = os.path.relpath(p, s.root.resolve()).replace("\\", "/")
    s.artifacts = [a for a in s.artifacts if a["path"] != rel] + [{"path": rel, "action": action}]


def list_files(s, path="."):
    p = _safe(s, path)
    if not p.exists():
        return "Introuvable."
    return "\n".join(sorted(x.name + ("/" if x.is_dir() else "") for x in p.iterdir())) or "(vide)"


def read_file(s, path, start_line=1, max_lines=200):
    p = _safe(s, path)
    if not p.is_file():
        return "Fichier introuvable."
    if not _is_text(p):
        return "Fichier non texte (importez-le avec le bouton 📎 pour en extraire le contenu)."
    lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    a = max(int(start_line) - 1, 0)
    b = a + max(int(max_lines), 1)
    out = "\n".join(f"{i + 1}: {l}" for i, l in enumerate(lines[a:b], a))
    if b < len(lines):
        out += f"\n[... {len(lines) - b} lignes suivantes : relire avec start_line={b + 1}]"
    return out or "(fichier vide)"


def write_file(s, path, content):
    p = _safe(s, path)
    existed = p.exists()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    _track(s, p, "modifié" if existed else "créé")
    return f"Écrit {len(content)} caractères dans {path}."


def edit_file(s, path, old, new):
    p = _safe(s, path)
    if not p.is_file():
        return "Fichier introuvable."
    text = p.read_text(encoding="utf-8", errors="replace")
    n = text.count(old)
    if n == 0:
        return "Texte à remplacer introuvable : relisez le fichier et copiez le texte exact."
    if n > 1:
        return f"Le texte apparaît {n} fois : donnez plus de contexte pour qu'il soit unique."
    p.write_text(text.replace(old, new, 1), encoding="utf-8")
    _track(s, p, "modifié")
    return f"Modifié : {path}"


def find_files(s, pattern="*"):
    root = s.root.resolve()
    res = []
    for f in _walk(root):
        rel = os.path.relpath(f, root).replace("\\", "/")
        if fnmatch.fnmatch(rel, pattern) or fnmatch.fnmatch(os.path.basename(rel), pattern):
            res.append(rel)
            if len(res) >= 100:
                res.append("[... liste tronquée à 100]")
                break
    return "\n".join(res) or "Aucun fichier."


def search_text(s, query, path=".", file_pattern="*"):
    base = _safe(s, path)
    try:
        rx = re.compile(query, re.I)
    except re.error:
        rx = re.compile(re.escape(query), re.I)
    root = s.root.resolve()
    files = [str(base)] if base.is_file() else _walk(base)
    res = []
    for f in files:
        if not fnmatch.fnmatch(os.path.basename(f), file_pattern):
            continue
        try:
            if os.path.getsize(f) > 1_000_000 or not _is_text(f):
                continue
            for i, line in enumerate(open(f, encoding="utf-8", errors="replace"), 1):
                if rx.search(line):
                    res.append(f"{os.path.relpath(f, root).replace(chr(92), '/')}:{i}: {line.strip()[:200]}")
                    if len(res) >= 50:
                        return "\n".join(res) + "\n[... résultats tronqués à 50]"
        except OSError:
            continue
    return "\n".join(res) or "Aucun résultat."


def _decode(b: bytes) -> str:
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("cp850", errors="replace")


def _run(cmd, s, shell):
    try:
        r = subprocess.run(cmd, shell=shell, cwd=str(s.root), capture_output=True, timeout=60)
    except subprocess.TimeoutExpired:
        return "Délai dépassé (60 s)."
    out = _decode(r.stdout) + _decode(r.stderr)
    return (out.strip() or "(aucune sortie)") + f"\n[code de sortie : {r.returncode}]"


def run_command(s, command):
    return _run(command, s, True)


def run_python(s, code):
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, "run.py")
        open(f, "w", encoding="utf-8").write(code)
        return _run([sys.executable, "-I", f], s, False)


def web_search(s, query):
    try:
        from ddgs import DDGS
        res = DDGS().text(query, max_results=5)
    except Exception as e:
        return f"Recherche indisponible : {e}"
    return "\n\n".join(f"{x.get('title')}\n{x.get('href')}\n{x.get('body', '')}" for x in res) or "Aucun résultat."


def _private_host(host: str) -> bool:
    if host in ("localhost", "") or host.endswith(".local"):
        return True
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_private or ip.is_loopback or ip.is_link_local
    except ValueError:
        return False


def web_fetch(s, url):
    u = urlparse(url)
    if u.scheme not in ("http", "https") or _private_host(u.hostname or ""):
        return "URL refusée (seules les adresses web publiques http/https sont permises)."
    try:
        r = httpx.get(url, timeout=20, follow_redirects=True, headers={"User-Agent": "RYME-AI"})
    except Exception as e:
        return f"Page inaccessible : {e}"
    ctype = r.headers.get("content-type", "") if hasattr(r, "headers") else ""
    text = extract.html_to_text(r.text) if "html" in ctype or r.text.lstrip().startswith("<") else r.text
    return text[:6000] or "(page vide)"


def update_tasks(s, tasks):
    s.tasks = str(tasks)[:1500]
    return "Liste de tâches mise à jour."


def generate_image(s, prompt):
    from .media import service
    try:
        j = service.submit("image", {"prompt": prompt, "enhance": True}, prompt)
    except ValueError as e:
        return f"Impossible : {e}"
    return f"Création lancée (tâche {j['id']}). L'image apparaîtra dans l'Atelier (bibliothèque) dans quelques secondes ; ne mets pas de lien dans ta réponse."


def generate_video(s, prompt, seconds=5):
    from .media import service
    try:
        j = service.submit("video", {"prompt": prompt, "seconds": seconds, "enhance": True, "image_first": True}, prompt)
    except ValueError as e:
        return f"Impossible : {e}"
    return f"Création vidéo lancée (tâche {j['id']}). Elle prendra plusieurs minutes ; elle apparaîtra dans l'Atelier (bibliothèque)."


def _fn(name, desc, props, required):
    return {"type": "function", "function": {"name": name, "description": desc,
            "parameters": {"type": "object", "properties": props, "required": required}}}


def create_image(s, name, svg):
    n = studio.save_image(svg, name)
    return f"IMAGE_URL:/files/images/{n}\nImage 2D créée : {n}"


def create_video(s, name, scene):
    n, notes = studio.save_video(scene, name)
    extra = (" Voix indisponible (" + "; ".join(dict.fromkeys(notes)) + ") : sous-titres seulement.") if notes else ""
    return f"IMAGE_URL:/files/images/{n}\nVidéo 2D créée : {n}.{extra}"


S = {"type": "string"}
I = {"type": "integer"}
REGISTRY = {
    "list_files": (list_files, "never", _fn("list_files", "Liste les fichiers d'un dossier du projet.", {"path": S}, [])),
    "read_file": (read_file, "never", _fn("read_file", "Lit un fichier texte avec numéros de ligne.", {"path": S, "start_line": I, "max_lines": I}, ["path"])),
    "find_files": (find_files, "never", _fn("find_files", "Cherche des fichiers par motif (ex: *.py).", {"pattern": S}, ["pattern"])),
    "search_text": (search_text, "never", _fn("search_text", "Cherche un texte dans les fichiers du projet (comme grep).", {"query": S, "path": S, "file_pattern": S}, ["query"])),
    "write_file": (write_file, "edit", _fn("write_file", "Crée ou remplace un fichier.", {"path": S, "content": S}, ["path", "content"])),
    "edit_file": (edit_file, "edit", _fn("edit_file", "Remplace un texte exact et unique dans un fichier.", {"path": S, "old": S, "new": S}, ["path", "old", "new"])),
    "run_command": (run_command, "always", _fn("run_command", "Exécute une commande Windows (cmd) dans le dossier du projet.", {"command": S}, ["command"])),
    "run_python": (run_python, "always", _fn("run_python", "Exécute du code Python et renvoie la sortie.", {"code": S}, ["code"])),
    "web_search": (web_search, "never", _fn("web_search", "Recherche sur le web.", {"query": S}, ["query"])),
    "web_fetch": (web_fetch, "never", _fn("web_fetch", "Lit le texte d'une page web (URL publique).", {"url": S}, ["url"])),
    "update_tasks": (update_tasks, "never", _fn("update_tasks", "Note la liste des tâches (une par ligne, [ ] à faire, [x] fait).", {"tasks": S}, ["tasks"])),
    "create_image": (create_image, "never", _fn("create_image", "Crée une image 2D (dessin, logo, illustration, affiche) au format SVG. 'svg' = code SVG complet commençant par <svg viewBox=\"0 0 800 600\">, sans script ni lien externe.", {"name": S, "svg": S}, ["name", "svg"])),
    "create_video": (create_video, "never", _fn("create_video", "Crée une vidéo/animation 2D. 'scene' = JSON : {width,height,duration,background,objects:[{type:rect|circle|ellipse|triangle|line|text,x,y,w,h,r,fill,anim:[{prop,from,to,start,end,ease}]}], voice:femme|homme, narration:[{text,start}] = phrases dites à voix haute en français}. Exemple : " + studio.EXAMPLE, {"name": S, "scene": S}, ["name", "scene"])),
    "generate_image": (generate_image, "never", _fn("generate_image", "Génère une image par IA sur la carte graphique (description détaillée en anglais). Pour un dessin 2D vectoriel, utiliser create_image.", {"prompt": S}, ["prompt"])),
    "generate_video": (generate_video, "never", _fn("generate_video", "Génère une vidéo par IA sur la carte graphique à partir d'un texte (description en anglais, 2 à 10 secondes).", {"prompt": S, "seconds": {"type": "number"}}, ["prompt"])),
}


GPU_TOOLS = ('generate_image', 'generate_video')


def active_schemas() -> list:
    return [v[2] for k, v in REGISTRY.items() if not (config.LITE and k in GPU_TOOLS)]


def needs_approval(name: str, s) -> bool:
    level = REGISTRY.get(name, (None, "always"))[1]
    return level == "always" or (level == "edit" and not s.auto_edits)


def describe_call(name: str, args: dict) -> dict:
    a = args or {}
    if name == "run_command":
        txt = a.get("command", "")
    elif name == "run_python":
        txt = a.get("code", "")
    elif name == "write_file":
        txt = f"{a.get('path')}\n{str(a.get('content', ''))[:400]}"
    elif name == "edit_file":
        txt = f"{a.get('path')}\n- {str(a.get('old', ''))[:200]}\n+ {str(a.get('new', ''))[:200]}"
    else:
        txt = ", ".join(f"{k}={str(v)[:80]}" for k, v in a.items())
    return {"tool": name, "text": txt[:600]}


def call_tool(s, name: str, args) -> str:
    entry = REGISTRY.get(name)
    if not entry or (config.LITE and name in GPU_TOOLS):
        return f"Outil indisponible : {name}"
    if not isinstance(args, dict):
        args = {}
    try:
        out = str(entry[0](s, **args))
    except TypeError as e:
        return f"Arguments invalides pour {name} : {e}"
    except Exception as e:
        return f"Erreur de l'outil {name} : {e}"
    if len(out) > config.MAX_TOOL_CHARS and not out.startswith("IMAGE_URL:"):
        out = out[:config.MAX_TOOL_CHARS] + "\n[... résultat tronqué]"
    return out
