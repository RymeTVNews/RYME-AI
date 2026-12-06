"""Boucle d'agent : le modèle réfléchit (réponse affichée mot par mot), appelle des outils (avec autorisation), puis répond."""
import json
import re
import time
import httpx
from . import research, config, tools, studio

def _clean(text: str) -> str:
    """Retire la « réflexion » de qwen3 : <think>…</think>, bloc non fermé, ou réflexion suivie d'un </think> orphelin."""
    text = re.sub(r"<think>.*?(?:</think>|$)", "", text or "", flags=re.S)
    if "</think>" in text:
        text = text.split("</think>")[-1]
    return text.strip()


class OllamaError(Exception):
    pass


class _ThinkFilter:
    """Cache les passages <think>...</think> pendant l'affichage en continu (balises éventuellement coupées)."""
    OPEN, CLOSE = "<think>", "</think>"

    def __init__(self):
        self.buf, self.inside = "", False

    def feed(self, text: str) -> str:
        self.buf += text
        out = []
        while True:
            tag = self.CLOSE if self.inside else self.OPEN
            i = self.buf.find(tag)
            if i >= 0:
                if not self.inside:
                    out.append(self.buf[:i])
                self.buf = self.buf[i + len(tag):]
                self.inside = not self.inside
                continue
            keep = 0
            for k in range(min(len(tag) - 1, len(self.buf)), 0, -1):
                if tag.startswith(self.buf[-k:]):
                    keep = k
                    break
            cut = len(self.buf) - keep
            if not self.inside:
                out.append(self.buf[:cut])
            self.buf = self.buf[cut:]
            break
        return "".join(out)

    def flush(self) -> str:
        r = "" if self.inside else self.buf
        self.buf = ""
        return r


def _payload(messages: list, with_tools: bool, stream: bool, model: str = None, num_ctx: int = None, max_tokens: int = None) -> dict:
    model = model or config.MODEL
    if model.startswith("qwen3") and not config.THINK and messages and messages[0].get("role") == "system" \
            and "/no_think" not in messages[0].get("content", ""):
        messages = [dict(messages[0], content=messages[0]["content"] + " /no_think")] + list(messages[1:])
    p = {"model": model, "messages": messages, "stream": stream, "keep_alive": config.KEEP_ALIVE,
         "options": {"num_ctx": num_ctx or config.NUM_CTX, "num_predict": max_tokens or config.MAX_TOKENS}}
    if with_tools:
        p["tools"] = tools.active_schemas()
    if model.startswith("qwen3"):
        p["think"] = config.THINK
    return p


def _chat(messages: list, with_tools: bool = True) -> dict:
    r = httpx.post(f"{config.OLLAMA_URL}/api/chat", json=_payload(messages, with_tools, False), timeout=900)
    r.raise_for_status()
    return r.json()["message"]


def _chat_stream(messages: list, model: str = None, with_tools: bool = True, num_ctx: int = None, max_tokens: int = None):
    """Produit ("token", texte) au fil de l'eau, puis ("message", message_complet)."""
    filt, parts, calls = _ThinkFilter(), [], []
    payload = _payload(messages, with_tools, True, model, num_ctx, max_tokens)
    with httpx.stream("POST", f"{config.OLLAMA_URL}/api/chat", json=payload, timeout=900) as r:
        if r.status_code >= 400:
            r.read()
            r.raise_for_status()
        for line in r.iter_lines():
            if not line:
                continue
            chunk = json.loads(line)
            if chunk.get("error"):
                raise OllamaError(chunk["error"])
            m = chunk.get("message") or {}
            c = m.get("content") or ""
            if c:
                parts.append(c)
                vis = filt.feed(c)
                if vis:
                    yield "token", vis
            calls.extend(m.get("tool_calls") or [])
    tail = filt.flush()
    if tail:
        yield "token", tail
    msg = {"role": "assistant", "content": "".join(parts)}
    if calls:
        msg["tool_calls"] = calls
    yield "message", msg


def _size(h) -> int:
    return sum(len(m.get("content") or "") + len(json.dumps(m.get("tool_calls") or "")) for m in h)


def trim(s):
    """Garde la conversation dans la mémoire du modèle : retire les plus anciens échanges, puis raccourcit les résultats d'outils."""
    h, budget = s.history, config.NUM_CTX * 3
    while _size(h) > budget:
        j = next((i for i in range(2, len(h)) if h[i]["role"] == "user"), None)
        if j is None:
            break
        del h[1:j]
    if _size(h) > budget:
        for m in h[1:]:
            if m["role"] == "tool" and len(m["content"]) > 800:
                m["content"] = m["content"][:800] + "\n[... tronqué]"


def compact(s) -> str:
    """Résume la conversation pour libérer de la mémoire (comme /compact de Claude Code)."""
    msgs = s.history + [{"role": "user", "content":
                         "Résume cette conversation en 8 lignes maximum : demande, décisions, fichiers touchés, ce qui reste à faire."}]
    summary = _clean(_chat(msgs, with_tools=False).get("content", "")).strip()
    s.history = [s.history[0],
                 {"role": "user", "content": "Résumé de la conversation précédente :\n" + summary},
                 {"role": "assistant", "content": "Compris, je continue à partir de ce résumé."}]
    return summary


def _exec_calls(s, calls, approved: bool, images: list):
    for c in calls:
        fn = c["function"]
        name, args = fn["name"], fn.get("arguments") or {}
        if tools.needs_approval(name, s) and not approved:
            result = "Refusé par l'utilisateur : ne pas réessayer sans nouvelle demande."
        else:
            result = tools.call_tool(s, name, args)
        for line in result.splitlines():
            if line.startswith("IMAGE_URL:"):
                images.append(line[len("IMAGE_URL:"):].strip())
        s.history.append({"role": "tool", "tool_name": name, "content": result})


def _done(reply, images, streamed=False, pending=None, mode="agent") -> dict:
    d = {"type": "done", "reply": reply, "images": images, "streamed": streamed, "mode": mode}
    if pending:
        d["pending"] = pending
    return d


def _loop_gen(s, images: list):
    try:
        for _ in range(config.MAX_STEPS):
            trim(s)
            emitted, msg = False, None
            for kind, val in _chat_stream(s.history):
                if kind == "token":
                    emitted = True
                    yield {"type": "token", "text": val}
                else:
                    msg = val
            s.history.append(msg)
            calls = msg.get("tool_calls") or []
            reply = _clean(msg.get("content", "") or "").strip()
            if not calls:
                yield _done(reply, images, emitted)
                return
            if any(tools.needs_approval(c["function"]["name"], s) for c in calls):
                s.pending = calls
                items = [dict(tools.describe_call(c["function"]["name"], c["function"].get("arguments")),
                              ask=tools.needs_approval(c["function"]["name"], s)) for c in calls]
                yield _done(reply, images, emitted, items)
                return
            for c in calls:
                d = tools.describe_call(c["function"]["name"], c["function"].get("arguments"))
                yield {"type": "tool", "name": d["tool"], "text": d["text"][:100]}
            _exec_calls(s, calls, True, images)
    except httpx.ConnectError:
        yield _done("Ollama ne répond pas. Relancez RYME AI avec LANCER_RYME_AI.bat.", images)
        return
    except httpx.HTTPStatusError as e:
        yield _done(f"Ollama a renvoyé une erreur : {e.response.text[:300]}", images)
        return
    except OllamaError as e:
        yield _done(f"Ollama a renvoyé une erreur : {e}", images)
        return
    yield _done("Limite d'étapes atteinte sans réponse finale. Reformulez ou découpez la demande.", images)


_FAST = {"t": 0.0, "ok": False}


def _fast_model() -> str:
    """Modèle du mode rapide s'il est installé (vérifié au plus une fois par minute), sinon le modèle principal."""
    if config.FAST_MODEL == config.MODEL:
        return config.MODEL
    if time.time() - _FAST["t"] > 60:
        try:
            names = {m.get("name", "") for m in httpx.get(f"{config.OLLAMA_URL}/api/tags", timeout=5).json().get("models", [])}
            _FAST["ok"] = config.FAST_MODEL in names or config.FAST_MODEL + ":latest" in names
        except Exception:
            _FAST["ok"] = False
        _FAST["t"] = time.time()
    return config.FAST_MODEL if _FAST["ok"] else config.MODEL


def fast_stream(s, user_message: str):
    """Conversation rapide : pas d'outils, petit modèle, contexte court."""
    model = _fast_model()
    if model != config.FAST_MODEL and not s.fast_note:
        s.fast_note = True
        yield {"type": "note", "text": f"Petit modèle rapide non installé : j'utilise le modèle principal (plus lent). Pour l'installer : ollama pull {config.FAST_MODEL}"}
    s.history.append({"role": "user", "content": user_message})
    enriched = user_message
    if getattr(s, "web", True):
        q = research.should_search(user_message) and re.sub(r"\s+", " ", user_message).strip()
        if q:
            yield {"type": "tool", "name": "recherche web", "text": q[:100]}
        enriched, _q, err = research.enrich(user_message)
        if err:
            yield {"type": "note", "text": f"Recherche web impossible ({err[:80]}) : réponse sans internet."}
    recent = [{"role": m["role"], "content": m["content"][:1200]} for m in s.history[1:-1]
              if m["role"] in ("user", "assistant") and m.get("content") and not m.get("tool_calls")][-6:]
    recent.append({"role": "user", "content": enriched[:4000]})
    while recent and recent[0]["role"] != "user":
        recent.pop(0)
    msgs = [{"role": "system", "content": config.fast_prompt()}] + recent
    try:
        emitted, msg = False, None
        for kind, val in _chat_stream(msgs, model=model, with_tools=False, num_ctx=config.FAST_NUM_CTX):
            if kind == "token":
                emitted = True
                yield {"type": "token", "text": val}
            else:
                msg = val
        reply = _clean(msg.get("content", "") or "").strip()
        s.history.append({"role": "assistant", "content": reply})
        yield _done(reply, [], emitted, mode="rapide")
    except httpx.ConnectError:
        yield _done("Ollama ne répond pas. Relancez RYME AI avec LANCER_RYME_AI.bat.", [], mode="rapide")
    except httpx.HTTPStatusError as e:
        yield _done(f"Ollama a renvoyé une erreur : {e.response.text[:300]}", [], mode="rapide")
    except OllamaError as e:
        yield _done(f"Ollama a renvoyé une erreur : {e}", [], mode="rapide")


def studio_stream(s, kind: str, desc: str):
    """Agent Image / Vidéo 2D : le modèle écrit directement le SVG (ou la scène JSON), RYME l'extrait, le vérifie et l'enregistre.
    Beaucoup plus fiable pour un petit modèle que de passer le code dans un appel d'outil."""
    desc = " ".join((desc or "").split())[:1100] or ("un paysage de montagne" if kind == "image" else "un soleil qui se lève")
    s.history.append({"role": "user", "content": desc})
    model = config.STUDIO_MODEL or config.MODEL
    system = studio.SVG_SYSTEM if kind == "image" else studio.SCENE_SYSTEM
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": "Sujet : " + desc}]
    if getattr(s, "studio_note", ""):
        yield {"type": "note", "text": s.studio_note}
        s.studio_note = ""
    yield {"type": "tool", "name": "agent image 2D" if kind == "image" else "agent vidéo 2D",
           "text": "dessin en cours (1 à 5 minutes sur ce PC)"}
    fail = ""
    try:
        for attempt in (1, 2):
            text = ""
            for ev, val in _chat_stream(msgs, model=model, with_tools=False, num_ctx=3072, max_tokens=config.STUDIO_TOKENS):
                if ev == "message":
                    text = _clean(val.get("content", "") or "")
            try:
                if kind == "image":
                    name = studio.save_image(studio.repair_svg(text), desc[:30])
                    notes = []
                else:
                    name, notes = studio.save_video(studio.extract_scene(text), desc[:30])
                url = f"/files/images/{name}"
                reply = "Voici votre image." if kind == "image" else "Voici votre vidéo."
                if notes:
                    reply += " Voix indisponible (" + "; ".join(dict.fromkeys(notes)) + ") : sous-titres seulement."
                s.history.append({"role": "assistant", "content": reply})
                yield _done(reply, [url], mode="studio")
                return
            except ValueError as e:
                fail = str(e)
                if attempt == 1:
                    yield {"type": "note", "text": "Première version inutilisable, correction en cours…"}
                    msgs = msgs + [{"role": "assistant", "content": text[:3500]},
                                   {"role": "user", "content": f"Erreur : {fail} Renvoie la version corrigée COMPLÈTE, sans explication."}]
    except httpx.ConnectError:
        yield _done("Ollama ne répond pas. Relancez RYME AI avec LANCER_RYME_AI.bat.", [], mode="studio")
        return
    except (httpx.HTTPStatusError, OllamaError) as e:
        yield _done(f"Ollama a renvoyé une erreur : {str(e)[:300]}", [], mode="studio")
        return
    reply = f"Je n'ai pas réussi à créer {'l’image' if kind == 'image' else 'la vidéo'} ({fail[:150]}). Essayez une description plus simple et plus courte."
    s.history.append({"role": "assistant", "content": reply})
    yield _done(reply, [], mode="studio")


def _repair(s):
    """Après une interruption (bouton Arrêter) : referme proprement un appel d'outil resté sans réponse."""
    h = s.history
    if h and h[-1].get("role") == "assistant" and h[-1].get("tool_calls") and not s.pending:
        for c in h[-1]["tool_calls"]:
            h.append({"role": "tool", "tool_name": c["function"]["name"], "content": "Interrompu."})


def run_stream(s, user_message: str):
    if s.pending:  # l'utilisateur écrit au lieu de répondre à la demande d'autorisation : on annule
        for c in s.pending:
            s.history.append({"role": "tool", "tool_name": c["function"]["name"],
                              "content": "Annulé : l'utilisateur a envoyé un autre message."})
        s.pending = None
    _repair(s)
    if getattr(s, "web", True):
        q = research.should_search(user_message) and re.sub(r"\s+", " ", user_message).strip()
        if q:
            yield {"type": "tool", "name": "recherche web", "text": q[:100]}
        user_message, _q, err = research.enrich(user_message)
        if err:
            yield {"type": "note", "text": f"Recherche web impossible ({err[:80]}) : réponse sans internet."}
    s.history.append({"role": "user", "content": user_message})
    yield from _loop_gen(s, [])


def resume_stream(s, approve: bool):
    if not s.pending:
        yield _done("Aucune action en attente.", [])
        return
    calls, s.pending, images = s.pending, None, []
    _exec_calls(s, calls, approve, images)
    yield from _loop_gen(s, images)


def _last(gen) -> dict:
    last = {}
    for ev in gen:
        if ev.get("type") == "done":
            last = ev
    return {k: v for k, v in last.items() if k not in ("type", "streamed")}


def run(s, user_message: str) -> dict:
    return _last(run_stream(s, user_message))


def run_studio(s, kind: str, desc: str) -> dict:
    return _last(studio_stream(s, kind, desc))


def run_fast(s, user_message: str) -> dict:
    return _last(fast_stream(s, user_message))


def resume(s, approve: bool) -> dict:
    return _last(resume_stream(s, approve))
