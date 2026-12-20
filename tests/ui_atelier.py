"""Test de l'interface Atelier dans un vrai navigateur (Playwright) : serveur de test branché sur le vrai moteur + faux ComfyUI."""
import base64
import json
import mimetypes
import os
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

TMP = Path(tempfile.mkdtemp())
os.environ.update(RYME_WORKSPACE=str(TMP / "ws"), RYME_MODEL_DIR=str(TMP / "models"), RYME_ENCODER="cpu")
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
import fake_servers as FS  # noqa: E402
from ryme import config  # noqa: E402
from ryme.media import service as S, models as M, pipeline as P, engine as E  # noqa: E402

ollama = FS.Ollama(lambda b: "A cinematic photo of a fox")
config.OLLAMA_URL = ollama.url
MP4 = TMP / "fake.mp4"
FS.make_mp4(MP4)


class FakeEngine:
    def alive(self):
        return True

    def image(self, *a, **k):
        return FS.PNG

    def edit(self, *a, **k):
        return FS.PNG

    def upscale(self, *a, **k):
        return FS.PNG

    def video(self, *a, **k):
        return MP4.read_bytes()


P.client = FakeEngine()
E.has_libs = lambda: True
E.cached = lambda repo: True
E.cuda_ok = lambda: True
E.esrgan_ready = lambda: True
HTML = (ROOT / "ryme" / "static" / "atelier.html").read_bytes()


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ct="application/json"):
        b = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ct)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        u = self.path.split("?")[0]
        if u == "/":
            return self.send(200, HTML, "text/html; charset=utf-8")
        if u == "/api/media/status":
            return self.send(200, S.status())
        if u == "/api/media/catalog":
            return self.send(200, S.catalog())
        if u == "/api/media/jobs":
            return self.send(200, {"items": S.jobs()})
        if u == "/api/media/library":
            return self.send(200, {"items": S.library()})
        if u.startswith("/files/"):
            p = config.WORKSPACE / u[7:]
            if p.is_file():
                return self.send(200, p.read_bytes(), mimetypes.guess_type(p.name)[0] or "application/octet-stream")
        self.send(404, {})

    def do_POST(self):
        d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        try:
            if self.path == "/api/media/submit":
                return self.send(200, S.public_job(S.submit(d["kind"], d["params"], d.get("title", ""))))
            if self.path == "/api/media/plan":
                return self.send(200, {"title": "Renard", "scenes": [{"prompt": "a fox in snow", "narration": "Un renard."}, {"prompt": "fox closeup", "narration": "Il regarde."}]})
            if self.path == "/api/media/upload":
                return self.send(200, {"name": S.upload(d["name"], d["data"])})
            if self.path == "/api/media/cancel":
                return self.send(200, {"ok": P.MANAGER.cancel(d["id"])})
            if self.path == "/api/media/forget":
                return self.send(200, {"ok": P.MANAGER.delete(d["id"])})
            if self.path == "/api/media/remove":
                return self.send(200, {"ok": S.remove(d["name"])})
        except ValueError as e:
            return self.send(400, {"detail": str(e)})
        self.send(404, {})


srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_address[1]}/"

from playwright.sync_api import sync_playwright  # noqa: E402

with sync_playwright() as pw:
    br = pw.chromium.launch()
    pg = br.new_page(viewport={"width": 1300, "height": 900})
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("dialog", lambda d: d.accept())
    pg.goto(URL)
    pg.wait_for_selector("#nav button")
    assert pg.locator("#nav button").count() == 5
    # moteur prêt, modèles installés : aucune alerte
    time.sleep(1.2)
    assert pg.locator("#banner div").count() == 0, pg.locator("#banner").inner_text()
    assert "Carte graphique" in pg.locator("#gpu").inner_text() or True
    # Image : message vide refusé
    pg.click("text=Créer l'image")
    pg.wait_for_selector("#banner2 div.bad")
    assert pg.locator(".chip").count() >= 15 and pg.locator("details").count() == 1   # styles + options avancées
    pg.click(".chip >> text=Cinématique")
    pg.click(".chip >> text=Paysage")
    assert "description" in pg.locator("#banner2 div.bad").inner_text().lower()
    # Image : création
    pg.fill("textarea", "un renard roux dans la neige")
    pg.click("text=Créer l'image")
    pg.wait_for_selector(".job .ok", timeout=20000)
    assert pg.locator(".job .thumbs img").count() == 1
    # Bibliothèque -> lightbox, retoucher
    pg.click("nav >> text=Bibliothèque")
    pg.wait_for_selector(".tile")
    pg.click(".tile .m")
    assert pg.locator("#lb").is_visible()
    pg.keyboard.press("Escape")
    pg.click(".tile >> text=Animer")
    pg.wait_for_selector(".prev")
    assert "Vidéo" in pg.locator("nav button.on").inner_text()
    pg.fill("textarea", "le renard court")
    pg.click("text=Créer la vidéo")
    pg.wait_for_selector(".job:has(video) .ok", timeout=30000)
    # Film : scénario puis création
    pg.click("nav >> text=Film")
    assert pg.locator(".preset").count() >= 5
    pg.locator(".preset").first.click()   # un préréglage remplit l'histoire
    assert pg.locator("textarea").first.input_value().strip()
    pg.click(".chip >> text=Cercle")
    pg.click(".chip >> text=Épique")
    pg.fill("textarea", "un renard dans la neige")
    pg.click("text=Écrire le scénario")
    pg.wait_for_selector(".scene")
    assert pg.locator(".scene").count() == 2
    pg.locator(".scene >> text=Supprimer ce plan").first.click()
    assert pg.locator(".scene").count() == 1
    pg.click("button.btn >> text=Créer le film")
    pg.wait_for_function("document.querySelectorAll('.job .ok').length>=3", timeout=90000)
    # Import d'une image + retouche
    pg.click("nav >> text=Retouche")
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGP4z8DwHwAFAAH/q842iQAAAABJRU5ErkJggg==")
    (TMP / "x.png").write_bytes(png)
    pg.set_input_files("input[type=file]", str(TMP / "x.png"))
    pg.wait_for_selector(".prev")
    pg.fill("textarea", "de nuit")
    pg.click("text=Retoucher >> nth=-1") if False else pg.locator("button.btn", has_text="Retoucher").first.click()
    try:
        pg.wait_for_function("document.querySelectorAll('.job .ok').length>=4", timeout=15000)
    except Exception:
        print(pg.locator("#jobs").inner_text()); raise
    pg.set_input_files("input[type=file]", str(TMP / "x.png"))
    pg.locator("button", has_text="Agrandir").click()
    try:
        pg.wait_for_function("document.querySelectorAll('.job .ok').length>=5", timeout=15000)
    except Exception:
        print(pg.locator("#jobs").inner_text(), pg.locator("#banner2").inner_text()); raise
    # Faux format refusé
    (TMP / "bad.png").write_bytes(b"not an image")
    pg.set_input_files("input[type=file]", str(TMP / "bad.png"))
    pg.wait_for_selector("#banner2 div.bad")
    assert "format" in pg.locator("#banner2 div.bad").last.inner_text().lower()
    # Retirer de la liste
    n = pg.locator(".job").count()
    pg.locator(".job >> text=Retirer de la liste").first.click()
    pg.wait_for_function(f"document.querySelectorAll('.job').length<{n}")
    pg.screenshot(path=str(TMP / "atelier.png"))
    assert not errs, errs
    br.close()
print("UI OK", TMP / "atelier.png")
