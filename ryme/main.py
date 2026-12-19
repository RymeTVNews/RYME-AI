"""Serveur local : http://127.0.0.1:8000"""
import json
import mimetypes
import re
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from . import orchestrator, commands, attachments, api, config, router
from .media import service as media
from .session import Session

for _ext, _type in ((".svg", "image/svg+xml"), (".webm", "video/webm"), (".mp4", "video/mp4"), (".wav", "audio/wav"), (".json", "application/json")):
    mimetypes.add_type(_type, _ext)   # Windows ne les connaît pas toujours : sans cela les images SVG ne s'affichent pas

app = FastAPI(title=config.NAME)
SESSIONS: dict[str, Session] = {}
app.mount("/files", StaticFiles(directory=str(config.WORKSPACE)), name="files")
INLINE_IMAGES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}


class FileIn(BaseModel):
    name: str
    data: str   # contenu en base64


class Msg(BaseModel):
    message: str = ""
    files: list[FileIn] = []
    session_id: str = "default"
    auto_edits: bool | None = None
    mode: str | None = None
    web: bool | None = None


class Approve(BaseModel):
    session_id: str = "default"
    approve: bool = False


class Reset(BaseModel):
    session_id: str = "default"


class NameIn(BaseModel):
    session_id: str = "default"
    name: str = ""


def _sess(sid: str) -> Session:
    return SESSIONS.setdefault(sid, Session())


def _pack(s: Session, out: dict) -> dict:
    out.setdefault("images", [])
    out["root"] = str(s.root)
    out["tasks"] = s.tasks
    out["auto_edits"] = s.auto_edits
    out["artifacts"] = len(s.artifacts)
    out["mode"] = s.mode
    out["web"] = s.web
    return out


def _prepare(s: Session, m: Msg):
    """Renvoie (réponse immédiate ou None, texte à donner au modèle, mode à utiliser)."""
    if m.auto_edits is not None:
        s.auto_edits = m.auto_edits
    if m.web is not None:
        s.web = m.web
    if m.mode in ("auto", "rapide", "agent"):
        s.mode = m.mode
    text = m.message.strip()
    sr = router.studio_request(text)
    cmd = re.match(r"^/(image|vid[ée]o)\b\s*(.*)$", text, re.I | re.S)
    if cmd:
        sr = ("image" if cmd.group(1).lower() == "image" else "video", cmd.group(2).strip())
    if sr and not config.LITE and not re.search(r"\b2d\b|svg|vectori", text, re.I):
        kind = "image" if sr[0] == "image" else "video"
        if media.can_run(kind) and not m.files:
            body = sr[1] if not cmd else cmd.group(2).strip()
            if body:
                job = media.submit(kind, {"prompt": body, "enhance": True, "motion": "images"}, body)
                what = "l'image" if kind == "image" else "la vidéo (plusieurs minutes)"
                return {"reply": f"C'est lancé : {what} se crée sur votre carte graphique. Suivez-la dans l'**Atelier** (page d'accueil, onglet Bibliothèque).",
                        "images": [], "mode": "atelier", "job": job["id"]}, "", ""
    if sr:
        desc, s.studio_note = sr[1], ""
        if m.files:   # fichier joint = référence : on le décrit puis on crée à partir de la description
            ref, s.studio_note = attachments.reference_text([f.model_dump() for f in m.files])
            if ref:
                desc = (desc[:350] + " | Référence (image jointe) : " + ref)[:1100]
        return None, desc, "studio-" + sr[0]
    if text.startswith("/") and not m.files:
        out = commands.handle(s, text)
        if out is not None:
            if "prompt" in out:
                return None, out["prompt"], "agent"
            return out, "", ""
    mode = router.choose(s, text, bool(m.files))
    if m.files:
        text = attachments.build_message(s, [f.model_dump() for f in m.files], text)
    return None, text, mode


def _stream(s: Session, gen):
    def it():
        try:
            for ev in gen:
                if ev.get("type") == "done":
                    _pack(s, ev)
                yield json.dumps(ev, ensure_ascii=False) + "\n"
        except Exception as e:  # ne jamais laisser le navigateur sans réponse
            yield json.dumps(_pack(s, {"type": "done", "reply": f"Erreur interne : {e}", "streamed": False}), ensure_ascii=False) + "\n"
    return StreamingResponse(it(), media_type="application/x-ndjson")


def _guard(fn):
    try:
        return fn()
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/")
def home():
    return FileResponse(Path(__file__).parent / "static" / ("atelier.html" if not config.LITE else "index.html"))


@app.get("/chat-page")
def chat_page():
    return FileResponse(Path(__file__).parent / "static" / "index.html")


@app.get("/health")
def health():
    return {"name": config.NAME, "model": config.MODEL, "ffmpeg": bool(config.ffmpeg_path())}


@app.post("/chat")
def chat(m: Msg):
    s = _sess(m.session_id)
    imm, text, mode = _prepare(s, m)
    if imm is None:
        if mode.startswith("studio-"):
            imm = orchestrator.run_studio(s, mode[7:], text)
        else:
            imm = orchestrator.run_fast(s, text) if mode == "rapide" else orchestrator.run(s, text)
    return _pack(s, imm)


@app.post("/chat/stream")
def chat_stream(m: Msg):
    s = _sess(m.session_id)
    imm, text, mode = _prepare(s, m)
    if imm is not None:
        gen = iter([dict(imm, type="done", streamed=False)])
    elif mode.startswith("studio-"):
        gen = orchestrator.studio_stream(s, mode[7:], text)
    elif mode == "rapide":
        gen = orchestrator.fast_stream(s, text)
    else:
        gen = orchestrator.run_stream(s, text)
    return _stream(s, gen)


@app.post("/approve")
def approve(a: Approve):
    s = _sess(a.session_id)
    return _pack(s, orchestrator.resume(s, a.approve))


@app.post("/approve/stream")
def approve_stream(a: Approve):
    s = _sess(a.session_id)
    return _stream(s, orchestrator.resume_stream(s, a.approve))


@app.post("/reset")
def reset(r: Reset):
    _sess(r.session_id).reset()
    return {"ok": True}


# ---- menu latéral ----
@app.get("/api/tree")
def api_tree(session_id: str = "default", path: str = "."):
    return _guard(lambda: api.tree(_sess(session_id), path))


@app.get("/api/file")
def api_file(session_id: str = "default", path: str = ""):
    return _guard(lambda: api.read(_sess(session_id), path))


@app.get("/api/download")
def api_download(session_id: str = "default", path: str = ""):
    p = _guard(lambda: api.resolve(_sess(session_id), path))
    if not p.is_file():
        raise HTTPException(status_code=404, detail="Fichier introuvable.")
    headers = {"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox"}
    if p.suffix.lower() in INLINE_IMAGES:
        return FileResponse(p, headers=headers)
    return FileResponse(p, filename=p.name, headers=headers)   # téléchargement, jamais affiché dans la page


@app.get("/api/search")
def api_search(session_id: str = "default", q: str = "", scope: str = "project"):
    if scope == "web":
        return {"results": _guard(lambda: api.search_web(q))}
    return {"results": api.search_project(_sess(session_id), q)}


@app.post("/api/tomp4")
async def tomp4(request: Request):
    if request.headers.get("x-ryme") != "1":
        raise HTTPException(status_code=403, detail="Requête refusée.")
    data = await request.body()
    mp4 = await run_in_threadpool(lambda: _guard(lambda: api.to_mp4(data)))
    return Response(content=mp4, media_type="video/mp4", headers={"Content-Disposition": 'attachment; filename="video.mp4"'})


@app.get("/api/creations")
def creations():
    return {"items": api.creations()}


@app.get("/api/artifacts")
def api_artifacts(session_id: str = "default"):
    return {"items": api.artifacts(_sess(session_id))}


@app.get("/api/plugins")
def api_plugins():
    return api.plugin_list()


@app.post("/api/newproject")
def api_newproject(n: NameIn):
    return _pack(_sess(n.session_id), _guard(lambda: api.new_project(_sess(n.session_id), n.name)))


@app.post("/api/newfile")
def api_newfile(n: NameIn):
    return _guard(lambda: api.new_file(_sess(n.session_id), n.name))


@app.post("/api/newplugin")
def api_newplugin():
    return api.new_plugin()


# ---- Atelier image / vidéo ----
class MediaJob(BaseModel):
    kind: str
    params: dict = {}
    title: str = ""


class MediaId(BaseModel):
    id: str = ""


class MediaName(BaseModel):
    name: str = ""


class MediaPlan(BaseModel):
    idea: str = ""
    scenes: int = 4
    lang: str = "French"


class MediaEnhance(BaseModel):
    kind: str = "image"
    text: str = ""


@app.get("/api/media/status")
def media_status():
    return media.status()


@app.get("/api/media/catalog")
def media_catalog():
    return media.catalog()


@app.get("/api/media/diagnostic")
def media_diagnostic():
    return media.diagnostic_report()


@app.post("/api/media/test")
def media_test():
    return media.test_engine()


@app.post("/api/media/submit")
def media_submit(j: MediaJob):
    return media.public_job(_guard(lambda: media.submit(j.kind, j.params, j.title)))


@app.get("/api/media/jobs")
def media_jobs():
    return {"items": media.jobs()}


@app.post("/api/media/cancel")
def media_cancel(i: MediaId):
    return {"ok": media.P.MANAGER.cancel(i.id)}


@app.post("/api/media/forget")
def media_forget(i: MediaId):
    return {"ok": media.P.MANAGER.delete(i.id)}


@app.get("/api/media/library")
def media_library():
    return {"items": media.library()}


@app.post("/api/media/remove")
def media_remove(n: MediaName):
    return {"ok": _guard(lambda: media.remove(n.name))}


@app.post("/api/media/upload")
def media_upload(f: FileIn):
    return {"name": _guard(lambda: media.upload(f.name, f.data))}


@app.post("/api/media/plan")
def media_plan(p: MediaPlan):
    return _guard(lambda: media.plan(p.idea, p.scenes, p.lang))


@app.post("/api/media/enhance")
def media_enhance(e: MediaEnhance):
    return {"text": _guard(lambda: media.enhance_text(e.kind, e.text))}
