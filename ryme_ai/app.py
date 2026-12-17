"""Serveur web local de RYME AI (FastAPI + Uvicorn).

Interface graphique + API, toutes deux servies localement sur 127.0.0.1.
Aucune donnée n'est envoyée vers l'extérieur.
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import BANNER, __version__, config, hardware
from .engines import chat as chat_engine
from .engines import image as image_engine
from .engines import video as video_engine
from .engines import EngineError
from .styles import STYLES, apply_style
from .stories import generate_story
from .presets import PRESETS
from .export import build_storyboard_pdf, status as export_status
from .publishers import (
    PUBLISHER_TYPES,
    add_publisher,
    list_publishers,
    publish_video,
    remove_publisher,
    status as publishers_status,
)
from .scheduler import (
    add_schedule,
    list_schedules,
    remove_schedule,
    start_scheduler,
    stop_scheduler,
    status as scheduler_status,
)
from .tts import status as tts_status, synthesize as tts_synthesize

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("ryme.app")

app = FastAPI(title="RYME AI", version=__version__)

STATIC_DIR = Path(__file__).resolve().parent / "static"


# ---------------------------------------------------------------- models
class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage]
    stream: bool = False


class GenerateVideoRequest(BaseModel):
    prompt: str
    negative_prompt: str = "low quality, blurry, watermark, jitter"
    style: str | None = None
    frames: int | None = None
    steps: int | None = None
    height: int | None = None
    width: int | None = None
    fps: int | None = None


class GenerateImageRequest(BaseModel):
    prompt: str
    negative_prompt: str = "low quality, blurry"
    size: int | None = None
    steps: int | None = None


class StoryRequest(BaseModel):
    topic: str
    n_scenes: int = 3
    style: str | None = None
    frames_per_scene: int | None = None
    steps: int | None = None
    transition: str = "crossfade"
    music: bool = False
    music_mood: str = "ambient"
    sfx: bool = False
    music_volume: float = 0.5
    sfx_volume: float = 0.9
    narration: bool = False
    narration_voice: str = "fr"
    narration_rate: int = 160
    narration_volume: float = 1.0
    pdf: bool = False
    publish: bool = False
    publish_to: list[str] | None = None


class PresetApplyRequest(BaseModel):
    preset_id: str


class PublisherCreate(BaseModel):
    type: str
    name: str
    config: dict = {}


class PublisherDelete(BaseModel):
    id: str


class PublishRequest(BaseModel):
    file: str
    title: str
    description: str = ""
    tags: list[str] = []
    publisher_ids: list[str] | None = None


class ScheduleRequest(BaseModel):
    video_file: str
    title: str
    scheduled_at: str
    description: str = ""
    tags: list[str] = []
    publisher_ids: list[str] | None = None


class ScheduleDelete(BaseModel):
    id: str


# ---------------------------------------------------------------- routes
@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/status")
async def status():
    from .music import status as music_status
    from .soundfx import status as sfx_status
    from .transitions import TRANSITIONS
    from .presets import status as presets_status
    return {
        "name": "RYME AI",
        "version": __version__,
        "local_only": True,
        "chat": {
            "engine": "Ollama (local)",
            "available": chat_engine.ChatEngine().available(),
            "model": config.OLLAMA_MODEL,
            "models": chat_engine.ChatEngine().list_models(),
        },
        "video": video_engine.status(),
        "image": image_engine.status(),
        "music": music_status(),
        "soundfx": sfx_status(),
        "transitions": TRANSITIONS,
        "presets": presets_status(),
        "export": export_status(),
        "publishers": publishers_status(),
        "scheduler": scheduler_status(),
        "tts": tts_status(),
        "hardware": hardware.profile(),
        "data_dir": str(config.DATA_DIR),
        "outputs": str(config.OUTPUT_DIR),
    }


@app.post("/api/chat")
async def chat(req: ChatRequest):
    engine = chat_engine.ChatEngine()
    if not engine.available():
        raise HTTPException(
            status_code=503,
            detail="Ollama n'est pas démarré. L'installateur le configure automatiquement. "
            "Assurez-vous qu'Ollama tourne en arrière-plan (ollama serve).",
        )
    messages = [{"role": m.role, "content": m.content} for m in req.messages]
    if req.stream:
        return StreamingResponse(engine.chat(messages, stream=True), media_type="text/event-stream")
    return {"content": engine.chat(messages, stream=False)}


@app.get("/api/styles")
async def styles():
    return {"styles": STYLES}


@app.post("/api/video")
async def generate_video(req: GenerateVideoRequest, progress=None):
    if not req.prompt.strip():
        raise HTTPException(status_code=400, detail="Le prompt est vide.")
    enhanced_prompt, style_label = apply_style(req.prompt.strip(), req.style)
    try:
        mp4 = video_engine.generate_video(
            prompt=enhanced_prompt,
            negative_prompt=req.negative_prompt,
            frames=req.frames,
            steps=req.steps,
            height=req.height,
            width=req.width,
            fps=req.fps,
        )
    except EngineError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    filename = f"ryme_{int(time.time())}_{uuid.uuid4().hex[:6]}.mp4"
    path = config.OUTPUT_DIR / filename
    path.write_bytes(mp4)
    return {
        "file": filename,
        "url": f"/outputs/{filename}",
        "bytes": len(mp4),
        "path": str(path),
        "style": style_label,
        "enhanced_prompt": enhanced_prompt,
    }


@app.post("/api/image")
async def generate_image(req: GenerateImageRequest):
    if not req.prompt.strip():
        raise HTTPException(status_code=400, detail="Le prompt est vide.")
    try:
        png = image_engine.generate_image(
            prompt=req.prompt.strip(),
            negative_prompt=req.negative_prompt,
            size=req.size,
            steps=req.steps,
        )
    except EngineError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    filename = f"ryme_{int(time.time())}_{uuid.uuid4().hex[:6]}.png"
    path = config.OUTPUT_DIR / filename
    path.write_bytes(png)
    return {"file": filename, "url": f"/outputs/{filename}", "bytes": len(png), "path": str(path)}


class TTSRequest(BaseModel):
    text: str
    voice: str = "fr"
    rate: int = 160
    volume: int = 100
    pitch: int = 50


@app.get("/api/tts")
async def tts_info():
    """Informations sur le moteur de synthèse vocale."""
    return tts_status()


@app.post("/api/tts")
async def tts_synth(req: TTSRequest):
    """Synthétise un texte en parole (WAV 16-bit)."""
    if not req.text.strip():
        raise HTTPException(status_code=400, detail="Le texte est vide.")
    if not tts_status().get("available"):
        raise HTTPException(status_code=503, detail="Moteur de synthèse vocale indisponible.")
    wav = tts_synthesize(req.text.strip(), voice=req.voice, rate=req.rate, volume=req.volume, pitch=req.pitch)
    if not wav:
        raise HTTPException(status_code=503, detail="Synthèse vocale échouée.")
    filename = f"ryme_tts_{int(time.time())}_{uuid.uuid4().hex[:6]}.wav"
    path = config.OUTPUT_DIR / filename
    path.write_bytes(wav)
    return {"file": filename, "url": f"/outputs/{filename}", "bytes": len(wav), "voice": req.voice}



@app.post("/api/story")
async def generate_story_endpoint(req: StoryRequest):
    """Génère une histoire complète en plusieurs clips, assemblée en une vidéo."""
    if not req.topic.strip():
        raise HTTPException(status_code=400, detail="Le sujet de l'histoire est vide.")
    try:
        result = generate_story(
            topic=req.topic.strip(),
            n_scenes=req.n_scenes,
            style=req.style,
            frames_per_scene=req.frames_per_scene,
            steps=req.steps,
            transition=req.transition,
            music=req.music,
            music_mood=req.music_mood,
            sfx=req.sfx,
            music_volume=req.music_volume,
            sfx_volume=req.sfx_volume,
            narration=req.narration,
            narration_voice=req.narration_voice,
            narration_rate=req.narration_rate,
            narration_volume=req.narration_volume,
        )
    except EngineError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    filename = f"ryme_story_{int(time.time())}_{uuid.uuid4().hex[:6]}.mp4"
    video_path = config.OUTPUT_DIR / filename
    video_path.write_bytes(result["mp4"])

    # --- export storyboard PDF ---
    pdf_url = None
    if req.pdf:
        try:
            pdf_bytes = build_storyboard_pdf(
                title=result["title"],
                scenes=result["scenes"],
                transition=result["transition"],
                audio=result["audio"],
                source=result["source"],
            )
            pdf_name = filename.replace(".mp4", ".pdf")
            (config.OUTPUT_DIR / pdf_name).write_bytes(pdf_bytes)
            pdf_url = f"/outputs/{pdf_name}"
        except Exception as exc:
            log.warning("Export PDF échoué : %s", exc)

    # --- publication automatique ---
    publish_result = None
    if req.publish:
        description = result["title"] + "\n\n" + "\n".join(
            f"Scène {s['index'] + 1} - {s['title']}: {s['description']}"
            for s in result["scenes"]
        )
        tags = [result["title"][:20], "RYMEAI", "video", "IA"]
        if result.get("transition"):
            tags.append(result["transition"])
        publish_result = publish_video(
            video_path=str(video_path),
            title=result["title"],
            description=description,
            tags=tags,
            publisher_ids=req.publish_to,
        )

    return {
        "file": filename,
        "url": f"/outputs/{filename}",
        "bytes": len(result["mp4"]),
        "path": str(video_path),
        "title": result["title"],
        "source": result["source"],
        "fps": result["fps"],
        "transition": result["transition"],
        "audio": result["audio"],
        "pdf_url": pdf_url,
        "publish": publish_result,
        "scenes": result["scenes"],
    }


@app.get("/api/presets")
async def presets():
    return {"presets": PRESETS}


@app.get("/api/publishers")
async def get_publishers():
    return {"publishers": list_publishers(), "types": PUBLISHER_TYPES}


@app.post("/api/publishers")
async def create_publisher(req: PublisherCreate):
    if req.type not in PUBLISHER_TYPES:
        raise HTTPException(status_code=400, detail=f"Type inconnu : {req.type}. Disponibles : {PUBLISHER_TYPES}")
    return add_publisher({"type": req.type, "name": req.name, "config": req.config})


@app.delete("/api/publishers")
async def delete_publisher(req: PublisherDelete):
    if not remove_publisher(req.id):
        raise HTTPException(status_code=404, detail="Publisher non trouvé.")
    return {"ok": True}


@app.post("/api/publish")
async def publish(req: PublishRequest):
    path = config.OUTPUT_DIR / Path(req.file).name
    if not path.exists():
        raise HTTPException(status_code=404, detail="Fichier vidéo non trouvé.")
    return publish_video(
        video_path=str(path),
        title=req.title,
        description=req.description,
        tags=req.tags,
        publisher_ids=req.publisher_ids,
    )


@app.get("/api/outputs")
async def list_outputs():
    """Liste les vidéos générées (pour le planificateur)."""
    items = []
    if config.OUTPUT_DIR.exists():
        for p in sorted(config.OUTPUT_DIR.iterdir(), reverse=True):
            if p.suffix.lower() in (".mp4", ".pdf"):
                items.append({"file": p.name, "type": p.suffix.lower()[1:],
                              "size": p.stat().st_size})
    return {"outputs": items}


@app.get("/api/schedules")
async def get_schedules():
    return {"schedules": list_schedules(), "status": scheduler_status()}


@app.post("/api/schedules")
async def create_schedule(req: ScheduleRequest):
    if not req.video_file.strip():
        raise HTTPException(status_code=400, detail="Fichier vidéo requis.")
    if not req.scheduled_at.strip():
        raise HTTPException(status_code=400, detail="Date de publication requise.")
    # validation simple de la date
    try:
        datetime.fromisoformat(req.scheduled_at)
    except ValueError:
        raise HTTPException(status_code=400, detail="Date invalide (format ISO).")
    return add_schedule({
        "video_file": req.video_file.strip(),
        "title": req.title,
        "description": req.description,
        "tags": req.tags,
        "publisher_ids": req.publisher_ids,
        "scheduled_at": req.scheduled_at.strip(),
    })


@app.delete("/api/schedules")
async def delete_schedule(req: ScheduleDelete):
    if not remove_schedule(req.id):
        raise HTTPException(status_code=404, detail="Planification non trouvée.")
    return {"ok": True}


@app.get("/outputs/{name}")
async def get_output(name: str):
    safe = Path(name).name  # empêche la traversée de chemin
    path = config.OUTPUT_DIR / safe
    if not path.exists():
        raise HTTPException(status_code=404, detail="Fichier non trouvé.")
    return FileResponse(path)


# ---------------------------------------------------------------- static
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.on_event("startup")
async def _startup():
    start_scheduler()


@app.on_event("shutdown")
async def _shutdown():
    stop_scheduler()


def run():
    print(BANNER)
    log.info("RYME AI démarre sur http://%s:%s", config.HOST, config.PORT)
    start_scheduler()
    import uvicorn
    uvicorn.run(app, host=config.HOST, port=config.PORT, log_level="info")


if __name__ == "__main__":
    run()
