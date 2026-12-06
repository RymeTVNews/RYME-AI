"""Studio 2D : images vectorielles (SVG) et vidéos 2D (scènes JSON animées).
Tout est validé ici : jamais de script, jamais de lien externe. Le navigateur dessine la scène lui-même."""
import json
import re
import xml.etree.ElementTree as ET
from . import config, tts

MAX_SVG = 200_000
SVG_NS = "http://www.w3.org/2000/svg"
_TAGS = {"svg", "g", "defs", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text", "tspan", "title", "desc",
         "lineargradient", "radialgradient", "stop", "clippath", "mask", "pattern", "symbol", "use", "style",
         "filter", "fegaussianblur", "feoffset", "feblend", "fecolormatrix", "femerge", "femergenode", "feflood", "fecomposite", "fedropshadow",
         "animate", "animatetransform", "animatemotion", "set", "mpath"}
_BAD_VALUE = re.compile(r"(javascript:|data:|@import|url\(\s*['\"]?(?!#)|expression\()", re.I)


def slug(name: str, ext: str) -> str:
    base = re.sub(r"\.(svg|json|scene)$", "", str(name or ""), flags=re.I)
    base = re.sub(r"[^\w\-]+", "_", base, flags=re.UNICODE).strip("_")[:40] or "creation"
    n, i = f"{base}{ext}", 2
    while (config.IMAGES_DIR / n).exists():
        n, i = f"{base}-{i}{ext}", i + 1
    return n


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def clean_svg(svg: str) -> str:
    """Valide et normalise un SVG. Lève ValueError avec un message clair (le modèle le lit et corrige)."""
    svg = str(svg or "").strip()
    if len(svg) > MAX_SVG:
        raise ValueError("SVG trop long (200 Ko maximum) : simplifiez le dessin.")
    svg = re.sub(r"^<\?xml[^>]*\?>\s*", "", svg)
    if "<!DOCTYPE" in svg.upper() or "<!ENTITY" in svg.upper():
        raise ValueError("DOCTYPE et ENTITY interdits : commencez directement par <svg>.")
    if not svg.lower().startswith("<svg"):
        raise ValueError("Le SVG doit commencer par <svg ...> et finir par </svg>.")
    ET.register_namespace("", SVG_NS)
    ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
    probe = svg if "xmlns=" in svg.split(">", 1)[0] else svg.replace("<svg", f'<svg xmlns="{SVG_NS}"', 1)
    try:
        root = ET.fromstring(probe)
    except ET.ParseError as e:
        raise ValueError(f"SVG mal formé ({e}). Fermez toutes les balises et mettez les attributs entre guillemets.")
    for el in root.iter():
        if not isinstance(el.tag, str) or _local(el.tag) not in _TAGS:
            raise ValueError(f"Balise interdite ou inconnue : <{_local(str(el.tag))}>. Utilisez seulement des formes SVG simples.")
        if _local(el.tag) == "style" and _BAD_VALUE.search(el.text or ""):
            raise ValueError("Style interdit (lien externe ou import).")
        for k, v in el.attrib.items():
            name = _local(k)
            if name.startswith("on"):
                raise ValueError("Gestionnaires d'événements (onclick…) interdits.")
            if name == "href" and not str(v).startswith("#"):
                raise ValueError("Liens interdits (sauf #id interne).")
            if _BAD_VALUE.search(str(v)):
                raise ValueError(f"Valeur interdite dans l'attribut {name}.")
    if root.get("viewBox") is None:
        w, h = re.sub(r"[^\d.]", "", root.get("width", "")) or "800", re.sub(r"[^\d.]", "", root.get("height", "")) or "600"
        root.set("viewBox", f"0 0 {w} {h}")
    vb = root.get("viewBox").replace(",", " ").split()
    try:
        vw, vh = float(vb[2]), float(vb[3])
        assert vw > 0 and vh > 0
    except (IndexError, ValueError, AssertionError):
        raise ValueError("viewBox invalide : utilisez par exemple viewBox=\"0 0 800 600\".")
    root.set("width", str(int(vw))) if root.get("width") is None else None
    root.set("height", str(int(vh))) if root.get("height") is None else None
    return ET.tostring(root, encoding="unicode")


# ---------------- vidéo 2D : scène JSON ----------------
TYPES = {"rect", "circle", "ellipse", "triangle", "line", "text"}
PROPS = {"x", "y", "w", "h", "r", "x2", "y2", "opacity", "rotation", "scale", "size", "fill", "stroke"}
EASE = {"linear", "in", "out", "inout"}
LOOP = {"", "none", "repeat", "pingpong"}
_COLOR = re.compile(r"^(#[0-9a-fA-F]{3,8}|[a-zA-Z]{3,20})$")
EXAMPLE = ('{"width":640,"height":360,"duration":5,"background":"#87ceeb","objects":['
           '{"type":"rect","x":320,"y":330,"w":640,"h":60,"fill":"#3a9d4f"},'
           '{"type":"circle","x":60,"y":120,"r":40,"fill":"#ffd400","anim":[{"prop":"x","from":60,"to":580,"start":0,"end":5,"ease":"inout"}]},'
           '{"type":"text","x":320,"y":40,"text":"Bonjour","size":36,"fill":"#222","anim":[{"prop":"opacity","from":0,"to":1,"start":0,"end":2}]}],'
           '"voice":"femme","narration":[{"text":"Bonjour ! Voici un soleil qui traverse le ciel.","start":0.5}]}')


def _num(v, name, lo=-5000, hi=5000):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ValueError(f"« {name} » doit être un nombre.")
    return max(lo, min(hi, float(v)))


def _color(v, name):
    if not isinstance(v, str) or not _COLOR.match(v):
        raise ValueError(f"Couleur invalide pour « {name} » : utilisez #rrggbb (ex : #ff8800).")
    return v


def clean_scene(scene) -> dict:
    if isinstance(scene, str):
        s = scene.strip()
        s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s)
        try:
            scene = json.loads(s)
        except json.JSONDecodeError as e:
            raise ValueError(f"JSON invalide ({e}). Exemple valide : {EXAMPLE}")
    if not isinstance(scene, dict) or not isinstance(scene.get("objects"), list) or not scene["objects"]:
        raise ValueError(f"La scène doit contenir une liste « objects » non vide. Exemple valide : {EXAMPLE}")
    out = {"width": int(_num(scene.get("width", 640), "width", 160, 1280)), "height": int(_num(scene.get("height", 360), "height", 160, 1280)),
           "duration": _num(scene.get("duration", 5), "duration", 1, 30), "fps": int(_num(scene.get("fps", 30), "fps", 12, 30)),
           "background": _color(scene.get("background", "#ffffff"), "background"), "objects": []}
    if len(scene["objects"]) > 150:
        raise ValueError("Trop d'objets (150 maximum).")
    for i, o in enumerate(scene["objects"]):
        if not isinstance(o, dict) or o.get("type") not in TYPES:
            raise ValueError(f"Objet {i + 1} : « type » doit être parmi {', '.join(sorted(TYPES))}.")
        c = {"type": o["type"]}
        for k in ("x", "y", "w", "h", "r", "x2", "y2", "size", "lineWidth"):
            if k in o:
                c[k] = _num(o[k], k, -5000, 5000)
        for k, lo, hi, d in (("opacity", 0, 1, 1), ("scale", 0, 50, 1), ("rotation", -3600, 3600, 0)):
            if k in o:
                c[k] = _num(o[k], k, lo, hi)
        for k in ("fill", "stroke"):
            if k in o:
                c[k] = _color(o[k], k)
        if o["type"] == "text":
            c["text"] = str(o.get("text", ""))[:100]
        anims = o.get("anim") or []
        if not isinstance(anims, list) or len(anims) > 12:
            raise ValueError(f"Objet {i + 1} : « anim » doit être une liste de 12 éléments maximum.")
        c["anim"] = []
        for a in anims:
            if not isinstance(a, dict) or a.get("prop") not in PROPS:
                raise ValueError(f"Objet {i + 1} : « prop » doit être parmi {', '.join(sorted(PROPS))}.")
            if a["prop"] in ("fill", "stroke"):
                f, t = _color(a.get("from"), "from"), _color(a.get("to"), "to")
            else:
                f, t = _num(a.get("from"), "from"), _num(a.get("to"), "to")
            st, en = _num(a.get("start", 0), "start", 0, 30), _num(a.get("end", out["duration"]), "end", 0, 30)
            if en <= st:
                raise ValueError(f"Objet {i + 1} : « end » doit être plus grand que « start ».")
            ease, loop = str(a.get("ease", "linear")).lower(), str(a.get("loop", "")).lower()
            if ease not in EASE or loop not in LOOP:
                raise ValueError(f"Objet {i + 1} : ease = linear|in|out|inout ; loop = repeat|pingpong.")
            c["anim"].append({"prop": a["prop"], "from": f, "to": t, "start": st, "end": en, "ease": ease, "loop": "" if loop == "none" else loop})
        out["objects"].append(c)
    nar = scene.get("narration") or []
    if not isinstance(nar, list) or len(nar) > 12:
        raise ValueError("« narration » doit être une liste de 12 phrases maximum : [{\"text\": \"...\", \"start\": 0.5}].")
    out["narration"] = []
    for x in nar:
        if isinstance(x, str):
            x = {"text": x}
        if not isinstance(x, dict) or not str(x.get("text", "")).strip():
            raise ValueError("Chaque phrase de « narration » doit avoir un « text » non vide.")
        out["narration"].append({"text": " ".join(str(x["text"]).split())[:300], "start": _num(x.get("start", 0), "start", 0, 60)})
    out["voice"] = str(scene.get("voice", "")).lower()
    if out["voice"] not in ("", "femme", "homme"):
        raise ValueError("« voice » doit être \"femme\" ou \"homme\".")
    return out


def save_image(svg: str, name: str) -> str:
    clean = clean_svg(svg)
    n = slug(name, ".svg")
    (config.IMAGES_DIR / n).write_text(clean, encoding="utf-8")
    return n


def save_video(scene, name: str):
    """Enregistre la scène ; génère la voix (WAV) de chaque phrase. Renvoie (nom du fichier, remarques)."""
    clean = clean_scene(scene)
    n = slug(name, ".scene.json")
    base, notes, audio, t, voice_ok = n[:-len(".scene.json")], [], [], 0.0, tts.available()
    if clean["narration"] and not voice_ok:
        notes.append("aucun moteur de voix disponible")
    for i, line in enumerate(clean["narration"], 1):
        url = dur = None
        if voice_ok:
            wav = config.IMAGES_DIR / f"{base}_voix{i}.wav"
            try:
                dur = tts.synthesize(line["text"], wav, clean["voice"])
                url = f"/files/images/{wav.name}"
            except tts.TtsError as e:
                notes.append(str(e))
                voice_ok = False
        if dur is None:
            dur = max(1.5, len(line["text"]) / 13.0)   # durée d'affichage des sous-titres sans voix
        st = max(line["start"], t)
        audio.append({"text": line["text"], "start": round(st, 2), "dur": round(dur, 2), "url": url})
        t = st + dur + 0.3
    if audio:
        clean["audio"] = audio
        clean["duration"] = round(min(60.0, max(clean["duration"], t + 0.4)), 2)
    (config.IMAGES_DIR / n).write_text(json.dumps(clean, ensure_ascii=False), encoding="utf-8")
    return n, notes


def creations(limit: int = 60) -> list:
    items = []
    for p in sorted(config.IMAGES_DIR.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        n = p.name.lower()
        kind = "video" if n.endswith(".scene.json") else "image" if n.endswith((".svg", ".png", ".jpg", ".jpeg", ".webp")) else None
        if kind:
            items.append({"name": p.name, "url": f"/files/images/{p.name}", "kind": kind})
        if len(items) >= limit:
            break
    return items


# ---------------- agents : consignes et extraction du résultat dans le texte du modèle ----------------
SVG_SYSTEM = ("Tu es un illustrateur. Réponds UNIQUEMENT avec le code SVG complet, de <svg viewBox=\"0 0 800 600\" xmlns=\"http://www.w3.org/2000/svg\"> jusqu'à </svg>, "
              "sans explication ni texte autour. Style : dessin 2D plat et coloré. Dessine d'abord un décor (fond, sol, ciel), puis le sujet bien centré et reconnaissable, puis quelques détails. "
              "Utilise des formes simples (rect, circle, ellipse, polygon, path, line), des dégradés, 15 à 35 éléments au total, des couleurs vives. Pas de script, pas de lien, pas de balise image. "
              "Exemple de structure : <svg viewBox=\"0 0 800 600\" xmlns=\"http://www.w3.org/2000/svg\"><rect width=\"800\" height=\"600\" fill=\"#87ceeb\"/>"
              "<rect y=\"430\" width=\"800\" height=\"170\" fill=\"#4caf50\"/><circle cx=\"650\" cy=\"110\" r=\"55\" fill=\"#ffd400\"/>"
              "<circle cx=\"400\" cy=\"250\" r=\"60\" fill=\"#f5c9a0\"/><rect x=\"350\" y=\"310\" width=\"100\" height=\"150\" rx=\"20\" fill=\"#d32f2f\"/></svg>")
SCENE_SYSTEM = ("Tu es un animateur 2D. Réponds UNIQUEMENT par un objet JSON (la scène), sans explication ni texte autour. Format : "
                "{width:640, height:360, duration:4 à 8 (secondes), background:\"#rrggbb\", voice:\"femme\" ou \"homme\", "
                "objects:[{type:rect|circle|ellipse|triangle|line|text, x, y (centre), w, h ou r, fill:\"#rrggbb\", anim:[{prop:x|y|w|h|r|opacity|rotation|scale|size|fill, from, to, start, end (secondes), ease:linear|in|out|inout, loop:repeat|pingpong}]}], "
                "narration:[{text:\"phrase en français\", start:secondes}]}. "
                "Les objets sont dessinés dans l'ordre : le fond d'abord. 8 à 20 objets, avec des mouvements visibles. narration = 2 à 4 phrases courtes en français qui décrivent ce qu'on voit. Exemple : " + EXAMPLE)


def _strip_fences(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", str(text or ""), flags=re.S)
    return re.sub(r"```[a-zA-Z]*", "", text).strip()


def repair_svg(text: str) -> str:
    """Extrait le SVG du texte du modèle ; si la réponse a été coupée, ferme les balises restées ouvertes."""
    text = _strip_fences(text)
    i = text.lower().find("<svg")
    if i < 0:
        raise ValueError("Aucun code SVG trouvé : répondez avec <svg viewBox=\"0 0 800 600\"> ... </svg>.")
    s = text[i:]
    j = s.lower().rfind("</svg>")
    if j >= 0:
        return s[:j + 6]
    s = s[:s.rfind(">") + 1] if ">" in s else s
    stack = []
    for m in re.finditer(r"<(/?)([A-Za-z][\w:-]*)([^<>]*?)(/?)>", s):
        close, name, _a, selfc = m.groups()
        if selfc:
            continue
        if close:
            if name in stack:
                while stack and stack.pop() != name:
                    pass
        else:
            stack.append(name)
    return s + "".join(f"</{n}>" for n in reversed(stack))


def _close_json(s: str) -> str:
    stack, instr, esc = [], False, False
    for ch in s:
        if instr:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                instr = False
        elif ch == '"':
            instr = True
        elif ch in "{[":
            stack.append("}" if ch == "{" else "]")
        elif ch in "}]" and stack:
            stack.pop()
    s = s + ('"' if instr else "")
    s = re.sub(r",\s*$", "", s)
    return s + "".join(reversed(stack))


def extract_scene(text: str):
    """Extrait l'objet JSON de la scène dans le texte du modèle (même coupé en cours de route)."""
    text = _strip_fences(text)
    i = text.find("{")
    if i < 0:
        raise ValueError("Aucun JSON trouvé : répondez uniquement avec l'objet JSON de la scène.")
    raw = text[i:]
    cands = [raw[:raw.rfind("}") + 1]] + [raw[:m.end()] for m in reversed(list(re.finditer(r"\}\s*,?", raw))[-40:])]
    last = None
    for c in cands:
        for attempt in (c, _close_json(c)):
            try:
                v = json.loads(attempt)
                if isinstance(v, dict) and "objects" in v:
                    return v
            except json.JSONDecodeError as e:
                last = e
    raise ValueError(f"JSON invalide ({last}). Répondez uniquement avec l'objet JSON complet de la scène.")
