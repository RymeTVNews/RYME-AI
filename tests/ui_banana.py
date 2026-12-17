"""Charge l'interface (index.html) dans un vrai navigateur avec les routes simulées et vérifie l'absence d'erreur JavaScript."""
import asyncio
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

TMP = Path(tempfile.mkdtemp())
os.environ["RYME_DATA_DIR"] = str(TMP / "data")
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import stubs  # noqa: E402
stubs.install()
from ryme_ai import app as A  # noqa: E402

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/":
            body, ct = (ROOT / "ryme_ai/static/index.html").read_bytes(), "text/html; charset=utf-8"
        else:
            fn = A.app.routes.get(("get", path))
            if not fn:
                self.send_response(404); self.end_headers(); return
            body, ct = json.dumps(asyncio.run(fn()), default=str).encode(), "application/json"
        self.send_response(200); self.send_header("Content-Type", ct); self.end_headers(); self.wfile.write(body)

srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
from playwright.sync_api import sync_playwright  # noqa: E402
errs = []
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1280, "height": 900})
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" and "404" not in m.text else None)
    pg.goto(f"http://127.0.0.1:{srv.server_port}/")
    pg.wait_for_timeout(1500)
    title = pg.title()
    n_btn = pg.locator("button").count()
    pg.screenshot(path=str(TMP / "ui.png"))
    b.close()
assert not errs, errs
print("UI OK", title, n_btn, "boutons", TMP / "ui.png")
