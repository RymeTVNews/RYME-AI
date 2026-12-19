"""Faux Ollama et petits fichiers de test (image PNG, vidéo MP4) pour tester sans carte graphique."""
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
