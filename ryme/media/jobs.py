"""File d'attente des créations : une seule à la fois sur la carte graphique, suivi, annulation, historique conservé."""
import json
import queue
import threading
import time
import uuid
from .. import config

JOBS_DIR = config.MEDIA_DIR / "jobs"
STATES = ("en_attente", "en_cours", "termine", "erreur", "annule")


class Ctl:
    def __init__(self, mgr, job):
        self.mgr, self.job = mgr, job

    def progress(self, message=None, percent=None):
        if message is not None:
            self.job["message"] = message
        if percent is not None:
            self.job["percent"] = max(0, min(100, int(percent)))
        self.mgr._save(self.job)

    def cancelled(self) -> bool:
        return self.job["id"] in self.mgr._cancel

    def add_file(self, name, kind):
        self.job["files"].append({"name": name, "url": f"/files/media/{name}", "kind": kind})
        self.mgr._save(self.job)


class JobManager:
    def __init__(self, runners=None):
        self.runners = runners if runners is not None else {}
        self.jobs: dict[str, dict] = {}
        self.q: queue.Queue = queue.Queue()
        self._cancel: set = set()
        self._lock = threading.Lock()
        self._worker = None
        self.on_cancel_running = None   # fonction appelée pour interrompre le calcul en cours
        JOBS_DIR.mkdir(parents=True, exist_ok=True)
        self._load()

    def _load(self):
        for p in sorted(JOBS_DIR.glob("*.json"), key=lambda x: x.stat().st_mtime)[-200:]:
            try:
                j = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if j.get("status") in ("en_attente", "en_cours"):
                j.update(status="erreur", error="Interrompu : RYME AI a été fermé pendant la création.", message="")
            self.jobs[j["id"]] = j

    def _save(self, job):
        try:
            (JOBS_DIR / f"{job['id']}.json").write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    def submit(self, kind, params, title=""):
        if kind not in self.runners:
            raise ValueError(f"type de création inconnu : {kind}")
        job = {"id": uuid.uuid4().hex[:10], "kind": kind, "title": (title or params.get("prompt", "") or kind)[:120], "params": params,
               "status": "en_attente", "message": "En file d'attente", "percent": None, "files": [], "error": "",
               "created": time.time(), "started": None, "finished": None}
        with self._lock:
            self.jobs[job["id"]] = job
            self._save(job)
            self.q.put(job["id"])
            if not self._worker or not self._worker.is_alive():
                self._worker = threading.Thread(target=self._loop, daemon=True)
                self._worker.start()
        return job

    def _loop(self):
        while True:
            try:
                jid = self.q.get(timeout=5)
            except queue.Empty:
                return
            job = self.jobs.get(jid)
            if not job or job["status"] != "en_attente":
                continue
            job.update(status="en_cours", started=time.time(), message="Démarrage…")
            self._save(job)
            try:
                self.runners[job["kind"]](job, Ctl(self, job))
                job["status"] = "annule" if jid in self._cancel else "termine"
                job["message"] = "Annulé" if jid in self._cancel else "Terminé"
                job["percent"] = 100 if job["status"] == "termine" else job["percent"]
            except Exception as e:
                if e.__class__.__name__ == "Cancelled" or jid in self._cancel:
                    job.update(status="annule", message="Annulé")
                else:
                    job.update(status="erreur", error=str(e) or e.__class__.__name__, message="")
            job["finished"] = time.time()
            self._save(job)

    def cancel(self, jid) -> bool:
        job = self.jobs.get(jid)
        if not job or job["status"] not in ("en_attente", "en_cours"):
            return False
        self._cancel.add(jid)
        if job["status"] == "en_attente":
            job.update(status="annule", message="Annulé", finished=time.time())
            self._save(job)
        elif self.on_cancel_running:
            self.on_cancel_running()
        return True

    def list(self, limit=60):
        return sorted(self.jobs.values(), key=lambda j: j["created"], reverse=True)[:limit]

    def get(self, jid):
        return self.jobs.get(jid)

    def delete(self, jid) -> bool:
        job = self.jobs.get(jid)
        if not job or job["status"] in ("en_attente", "en_cours"):
            return False
        self.jobs.pop(jid, None)
        try:
            (JOBS_DIR / f"{jid}.json").unlink()
        except OSError:
            pass
        return True
