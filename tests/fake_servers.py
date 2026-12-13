"""Faux ComfyUI et faux Ollama pour tester sans carte graphique."""
import json
import re
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

def _png():
    import shutil
    r = subprocess.run([shutil.which("ffmpeg"), "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=1", "-frames:v", "1", "-f", "image2", "-c:v", "png", "-"],
                       capture_output=True, check=True)
    return r.stdout


PNG = _png()


def make_mp4(path, seconds=2):
    import shutil
    subprocess.run([shutil.which("ffmpeg"), "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"testsrc=duration={seconds}:size=320x180:rate=24",
                    "-pix_fmt", "yuv420p", str(path)], check=True)


class Comfy:
    """Simule /prompt, /history, /queue, /view, /upload/image."""
    def __init__(self, tmp, fail_on=None, slow=0):
        self.prompts, self.uploads, self.interrupted, self.freed = [], [], 0, 0
        self.history, self.fail_on, self.n = {}, fail_on, 0
        self.mp4 = tmp / "fake.mp4"
        make_mp4(self.mp4)
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, body, ctype="application/json"):
                b = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                u = self.path
                if u.startswith("/system_stats"):
                    return self._send(200, {"system": {}})
                if u.startswith("/queue"):
                    return self._send(200, {"queue_running": [], "queue_pending": []})
                if u.startswith("/history/"):
                    pid = u.split("/")[-1].split("?")[0]
                    return self._send(200, {pid: outer.history[pid]} if pid in outer.history else {})
                if u.startswith("/view"):
                    return self._send(200, outer.mp4.read_bytes() if ".mp4" in u else PNG, "application/octet-stream")
                self._send(404, {})

            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0))
                body = self.rfile.read(n)
                if self.path == "/upload/image":
                    m = re.search(rb'filename="([^"]+)"', body)
                    name = m.group(1).decode()
                    outer.uploads.append(name)
                    return self._send(200, {"name": name, "subfolder": "", "type": "input"})
                if self.path == "/prompt":
                    wf = json.loads(body)["prompt"]
                    classes = {v["class_type"] for v in wf.values()}
                    if outer.fail_on and outer.fail_on in classes:
                        return self._send(400, {"error": {"message": "Prompt outputs failed validation"},
                                                "node_errors": {"1": {"class_type": outer.fail_on, "errors": [{"message": "Value not in list", "details": "unet_name"}]}}})
                    outer.n += 1
                    pid = f"p{outer.n}"
                    outer.prompts.append(wf)
                    out_id = [k for k, v in wf.items() if v["class_type"] in ("SaveImage", "SaveVideo")][0]
                    if wf[out_id]["class_type"] == "SaveVideo":
                        files = {"images": [{"filename": f"v{pid}.mp4", "subfolder": "video", "type": "output"}], "animated": [True]}
                    else:
                        files = {"images": [{"filename": f"i{pid}.png", "subfolder": "", "type": "output"}]}
                    outer.history[pid] = {"outputs": {out_id: files}, "status": {"status_str": "success"}}
                    return self._send(200, {"prompt_id": pid})
                if self.path == "/interrupt":
                    outer.interrupted += 1
                if self.path == "/free":
                    outer.freed += 1
                self._send(200, {})

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def stop(self):
        self.srv.shutdown()


class Ollama:
    def __init__(self, reply):
        self.reply, self.calls = reply, []
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                outer.calls.append((self.path, body))
                out = {"message": {"content": outer.reply(body)}} if self.path == "/api/chat" else {}
                b = json.dumps(out).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def stop(self):
        self.srv.shutdown()
