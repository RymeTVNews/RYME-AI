"""Plug-ins : des dossiers contenant un plugin.json qui ajoutent des commandes / (modèles de demandes).
Un plug-in ne contient aucun code : il ne fait que préparer une demande, et les autorisations habituelles s'appliquent."""
import json
from pathlib import Path
from . import config

SAMPLE = {
    "name": "Mon plug-in",
    "description": "Exemple : copiez ce dossier et changez les commandes",
    "commands": [{"name": "bonjour", "description": "Dire bonjour",
                  "default": "le monde",
                  "prompt": "Dis bonjour de façon amusante à : {args}"}]
}


def user_dir() -> Path:
    return config.WORKSPACE / "plugins"


def load_all() -> list:
    out = []
    for label, d in (("intégré", Path(__file__).parent / "plugins"), ("à vous", user_dir())):
        if not d.is_dir():
            continue
        for pj in sorted(d.glob("*/plugin.json")):
            try:
                data = json.loads(pj.read_text(encoding="utf-8"))
                cmds = [{"name": str(c["name"]).lstrip("/").strip().lower(), "description": str(c.get("description", "")),
                         "default": str(c.get("default", "")), "prompt": str(c["prompt"])}
                        for c in data.get("commands", []) if c.get("name") and c.get("prompt")]
            except Exception:
                continue
            if cmds:
                out.append({"id": pj.parent.name, "name": str(data.get("name", pj.parent.name)),
                            "description": str(data.get("description", "")), "source": label, "commands": cmds})
    return out


def find_command(name: str):
    name = name.lstrip("/").lower()
    for p in load_all():
        for c in p["commands"]:
            if c["name"] == name:
                return c
    return None


def expand(cmd: dict, args: str) -> str:
    return cmd["prompt"].replace("{args}", args.strip() or cmd.get("default") or "le sujet de la conversation")


def create_sample() -> Path:
    d = user_dir()
    n, target = 1, d / "mon-plugin"
    while target.exists():
        n += 1
        target = d / f"mon-plugin-{n}"
    target.mkdir(parents=True)
    (target / "plugin.json").write_text(json.dumps(SAMPLE, ensure_ascii=False, indent=2), encoding="utf-8")
    return target
