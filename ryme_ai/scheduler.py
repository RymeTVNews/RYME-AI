"""Planificateur de publication (programmer une publication à un moment futur).

Stocke les planifications localement dans `data/schedules.json`. Un agent
planifié (fil d'exécution) démarré avec le serveur vérifie périodiquement les
planifications arrivées à échéance et exécute la publication via le module
`publishers`.

100% local : les planifications sont stockées sur l'ordinateur.
"""
from __future__ import annotations

import json
import logging
import threading
import uuid
from datetime import datetime
from pathlib import Path

from . import config
from .publishers import publish_video

log = logging.getLogger("ryme.scheduler")

SCHEDULES_FILE = config.DATA_DIR / "schedules.json"
CHECK_INTERVAL = 20  # secondes entre deux vérifications

_lock = threading.Lock()
_stop = threading.Event()
_thread: threading.Thread | None = None


# ------------------------------------------------------------------ stockage
def load_schedules() -> list[dict]:
    if not SCHEDULES_FILE.exists():
        return []
    try:
        with open(SCHEDULES_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception as exc:
        log.warning("Planifications illisibles (%s).", exc)
        return []


def save_schedules(schedules: list[dict]) -> None:
    SCHEDULES_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(SCHEDULES_FILE, "w", encoding="utf-8") as f:
        json.dump(schedules, f, ensure_ascii=False, indent=2)


def list_schedules() -> list[dict]:
    now = datetime.now()
    schedules = load_schedules()
    for s in schedules:
        s["due"] = _is_due(s.get("scheduled_at"), now)
    # les plus proches en premier
    schedules.sort(key=lambda s: s.get("scheduled_at", ""), reverse=False)
    return schedules


def _is_due(scheduled_at: str, now: datetime) -> bool:
    try:
        sched = datetime.fromisoformat(scheduled_at)
    except (ValueError, TypeError):
        return False
    if sched.tzinfo is not None:
        now = now.replace(tzinfo=sched.tzinfo)
    return sched <= now


def add_schedule(schedule: dict) -> dict:
    with _lock:
        schedules = load_schedules()
        schedule.setdefault("id", f"sch_{uuid.uuid4().hex[:8]}")
        schedule.setdefault("status", "pending")
        schedule.setdefault("created_at", datetime.now().isoformat(timespec="seconds"))
        schedule.setdefault("result", None)
        schedules.append(schedule)
        save_schedules(schedules)
    return schedule


def remove_schedule(schedule_id: str) -> bool:
    with _lock:
        schedules = load_schedules()
        new = [s for s in schedules if s.get("id") != schedule_id]
        if len(new) == len(schedules):
            return False
        save_schedules(new)
        return True


# ------------------------------------------------------------------ exécution
def _run_due_once() -> int:
    """Vérifie et exécute les planifications arrivées à échéance. Renvoie le nombre exécuté."""
    now = datetime.now()
    with _lock:
        schedules = load_schedules()
        due = [s for s in schedules if s.get("status") == "pending" and _is_due(s.get("scheduled_at"), now)]
        if not due:
            return 0
        # marquer en cours
        for s in due:
            s["status"] = "running"
        save_schedules(schedules)

    executed = 0
    for s in due:
        video_path = config.OUTPUT_DIR / Path(s.get("video_file", "")).name
        try:
            if not video_path.exists():
                s["status"] = "failed"
                s["result"] = {"error": f"Fichier vidéo introuvable : {video_path}"}
                log.warning("Planification %s : fichier introuvable.", s.get("id"))
            else:
                res = publish_video(
                    video_path=str(video_path),
                    title=s.get("title", ""),
                    description=s.get("description", ""),
                    tags=s.get("tags", []),
                    publisher_ids=s.get("publisher_ids"),
                )
                s["status"] = "done" if res.get("success") else "failed"
                s["result"] = res
                s["executed_at"] = datetime.now().isoformat(timespec="seconds")
                log.info("Planification %s : %s (%d/%d réussi).",
                         s.get("id"), s["status"], res.get("success", 0),
                         res.get("success", 0) + res.get("failed", 0))
            executed += 1
        except Exception as exc:
            s["status"] = "failed"
            s["result"] = {"error": str(exc)}
            log.exception("Planification %s : erreur.", s.get("id"))
        finally:
            with _lock:
                schedules = load_schedules()
                for i, item in enumerate(schedules):
                    if item.get("id") == s.get("id"):
                        schedules[i] = s
                        break
                save_schedules(schedules)
    return executed


def _loop():
    while not _stop.is_set():
        try:
            _run_due_once()
        except Exception:
            log.exception("Erreur dans la boucle du planificateur.")
        _stop.wait(CHECK_INTERVAL)


def start_scheduler() -> bool:
    """Démarre l'agent planifié (une seule fois)."""
    global _thread
    if _thread and _thread.is_alive():
        return True
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="ryme-scheduler", daemon=True)
    _thread.start()
    log.info("Planificateur de publication démarré (vérification toutes les %ds).", CHECK_INTERVAL)
    return True


def stop_scheduler():
    _stop.set()
    if _thread:
        _thread.join(timeout=5)


def status() -> dict:
    schedules = load_schedules()
    pending = sum(1 for s in schedules if s.get("status") == "pending")
    return {
        "available": True,
        "running": bool(_thread and _thread.is_alive()),
        "interval": CHECK_INTERVAL,
        "total": len(schedules),
        "pending": pending,
    }
