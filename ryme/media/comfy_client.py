"""Dialogue avec ComfyUI : envoi d'un workflow, suivi, récupération du résultat."""
import json
import time
import urllib.parse
from .. import config
from . import http


class ComfyError(Exception):
    pass


class Cancelled(Exception):
    pass


def explain(body: str) -> str:
    """Message lisible à partir de la réponse d'erreur de ComfyUI."""
    try:
        d = json.loads(body)
    except ValueError:
        return body[:300]
    parts = []
    err = d.get("error") or {}
    if isinstance(err, dict) and err.get("message"):
        parts.append(err["message"])
    for nid, ne in (d.get("node_errors") or {}).items():
        for e in ne.get("errors", []):
            parts.append(f"{ne.get('class_type', nid)} : {e.get('message', '')} {e.get('details', '')}".strip())
    return " ; ".join(parts)[:500] or body[:300]


class ComfyClient:
    def __init__(self, url=None):
        self.url = (url or config.COMFYUI_URL).rstrip("/")

    def alive(self) -> bool:
        try:
            http.get_json(self.url + "/system_stats", timeout=3)
            return True
        except Exception:
            return False

    def upload_image(self, data: bytes, name: str) -> str:
        body, h = http.multipart({"overwrite": "true"}, "image", name, data, "image/png")
        _, raw = http.request("POST", self.url + "/upload/image", body, h, timeout=60)
        return json.loads(raw)["name"]

    def queue(self, workflow: dict) -> str:
        try:
            r = http.post_json(self.url + "/prompt", {"prompt": workflow, "client_id": "ryme"})
        except http.HttpError as e:
            raise ComfyError("ComfyUI a refusé la demande : " + explain(e.body))
        except OSError:
            from . import diagnostic
            raise ComfyError(diagnostic.down_message())
        return r["prompt_id"]

    def interrupt(self):
        try:
            http.post_json(self.url + "/interrupt", {})
        except Exception:
            pass

    def free(self):
        try:
            http.post_json(self.url + "/free", {"unload_models": True, "free_memory": True})
        except Exception:
            pass

    def _state(self, pid):
        q = http.get_json(self.url + "/queue")
        if any(len(x) > 1 and x[1] == pid for x in q.get("queue_running", [])):
            return "running", 0
        for i, x in enumerate(q.get("queue_pending", [])):
            if len(x) > 1 and x[1] == pid:
                return "pending", i + 1
        return "unknown", 0

    def wait(self, pid, on_progress=None, cancelled=None, timeout=None, poll=1.0):
        """Attend la fin du calcul. Renvoie la sortie du dossier history. Lève Cancelled / ComfyError."""
        timeout = timeout or config.JOB_TIMEOUT
        t0 = time.time()
        while True:
            if cancelled and cancelled():
                self.interrupt()
                raise Cancelled()
            if time.time() - t0 > timeout:
                self.interrupt()
                raise ComfyError("Délai dépassé : la création a pris trop de temps.")
            try:
                h = http.get_json(f"{self.url}/history/{pid}")
            except OSError:
                from . import diagnostic
                raise ComfyError("ComfyUI s'est arrêté pendant la création. " + (diagnostic.explain_log() or "Mémoire de la carte insuffisante ? Fermez les autres programmes et réessayez."))
            if pid in h:
                entry = h[pid]
                st = entry.get("status", {})
                if st.get("status_str") == "error":
                    msg = ""
                    for m in st.get("messages", []):
                        if m and m[0] == "execution_error":
                            d = m[1]
                            msg = f"{d.get('node_type', '')} : {d.get('exception_message', '')}".strip()
                    if "out of memory" in msg.lower():
                        msg = "Mémoire de la carte graphique insuffisante : réduisez la durée ou la taille. (" + msg[:120] + ")"
                    raise ComfyError("Erreur ComfyUI : " + (msg[:400] or "échec du calcul"))
                return entry
            if on_progress:
                try:
                    s, pos = self._state(pid)
                except Exception:
                    s, pos = "unknown", 0
                on_progress(s, pos, time.time() - t0)
            time.sleep(poll)

    @staticmethod
    def output_files(entry: dict, node_id: str) -> list:
        o = (entry.get("outputs") or {}).get(node_id, {})
        files = list(o.get("images", [])) + list(o.get("videos", [])) + list(o.get("gifs", []))
        return [f for f in files if isinstance(f, dict) and f.get("filename")]

    def fetch(self, f: dict) -> bytes:
        q = urllib.parse.urlencode({"filename": f["filename"], "subfolder": f.get("subfolder", ""), "type": f.get("type", "output")})
        return http.request("GET", f"{self.url}/view?{q}", timeout=300)[1]

    def run(self, workflow, out_node, on_progress=None, cancelled=None, timeout=None):
        """Lance un workflow et renvoie [(nom_de_fichier, octets)]."""
        pid = self.queue(workflow)
        entry = self.wait(pid, on_progress, cancelled, timeout)
        files = self.output_files(entry, out_node)
        if not files:
            raise ComfyError("ComfyUI n'a produit aucun fichier.")
        return [(f["filename"], self.fetch(f)) for f in files]
