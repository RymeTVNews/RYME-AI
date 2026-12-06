import sys, types, json, threading, urllib.request, urllib.parse, urllib.error, os, http.server
# --- shim minimal de httpx (le vrai n'est pas installé ici) ---
h = types.ModuleType("httpx")
class HTTPError(Exception): pass
class ConnectError(HTTPError): pass
class HTTPStatusError(HTTPError):
    def __init__(s, m, response): super().__init__(m); s.response = response
class Resp:
    def __init__(s, code, body): s.status_code, s.content = code, body; s.text = body.decode("utf-8","replace")
    def json(s): return json.loads(s.content)
    def raise_for_status(s):
        if s.status_code >= 400: raise HTTPStatusError("err", s)
def _req(method, url, params=None, json=None, timeout=None):
    if params: url += "?" + urllib.parse.urlencode(params)
    data = __import__("json").dumps(json).encode() if json is not None else None
    rq = urllib.request.Request(url, data=data, method=method, headers={"Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(rq, timeout=30) as r: return Resp(r.status, r.read())
    except urllib.error.HTTPError as e: return Resp(e.code, e.read())
    except urllib.error.URLError as e: raise ConnectError(str(e))
h.get = lambda url, **k: _req("GET", url, **k); h.post = lambda url, **k: _req("POST", url, **k)
h.HTTPError, h.ConnectError, h.HTTPStatusError = HTTPError, ConnectError, HTTPStatusError
sys.modules["httpx"] = h

# --- faux Ollama + faux ComfyUI ---
PNG = b"\x89PNG\r\n\x1a\nfake"
calls = {"chat": 0, "log": []}
class H(http.server.BaseHTTPRequestHandler):
    def log_message(s,*a): pass
    def _send(s, obj, raw=None):
        b = raw if raw is not None else json.dumps(obj).encode()
        s.send_response(200); s.send_header("Content-Length", str(len(b))); s.end_headers(); s.wfile.write(b)
    def do_POST(s):
        body = json.loads(s.rfile.read(int(s.headers.get("Content-Length",0))) or b"{}")
        calls["log"].append(s.path)
        if s.path == "/api/chat":
            calls["chat"] += 1
            if calls["chat"] == 1:
                return s._send({"message":{"role":"assistant","content":"","tool_calls":[{"function":{"name":"generate_image","arguments":{"prompt":"a cat"}}}]}})
            return s._send({"message":{"role":"assistant","content":"<think>hmm</think>Voilà ton image."}})
        if s.path == "/prompt":
            wf = body["prompt"]; assert wf["2"]["inputs"]["text"] == "a cat" and wf["7"]["class_type"] == "SaveImage"
            return s._send({"prompt_id":"abc"})
        s._send({})
    def do_GET(s):
        if s.path.startswith("/history/abc"):
            return s._send({"abc":{"outputs":{"7":{"images":[{"filename":"a.png","subfolder":"","type":"output"}]}}}})
        if s.path.startswith("/view"): return s._send(None, raw=PNG)
        s._send({})
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ.update(RYME_OLLAMA_URL=f"http://127.0.0.1:{port}", RYME_COMFYUI_URL=f"http://127.0.0.1:{port}", RYME_WORKSPACE="/tmp/t/ws")
sys.path.insert(0, "/home/claude/ryme-ai")
from ryme import orchestrator, tools, config

# 1) boucle agent + image
hist = orchestrator.new_session()
out = orchestrator.run(hist, "dessine un chat")
assert out["reply"] == "Voilà ton image.", out
assert len(out["images"]) == 1 and out["images"][0].startswith("/files/images/ryme_"), out
assert (config.IMAGES_DIR / os.path.basename(out["images"][0])).read_bytes() == PNG
assert "/api/generate" in calls["log"] and "/free" in calls["log"]   # VRAM libérée des deux côtés
# 2) fichiers + confinement
assert "Écrit" in tools.call_tool("write_file", {"path": "a/b.txt", "content": "salut"})
assert tools.call_tool("read_file", {"path": "a/b.txt"}) == "salut"
assert "interdit" in tools.call_tool("read_file", {"path": "../../etc/passwd"})
assert "interdit" in tools.call_tool("write_file", {"path": "../x", "content": "x"})
# 3) python : refusé par défaut, autorisé si case cochée (pas de docker ici)
assert "désactivée" in tools.call_tool("run_python", {"code": "print(1)"})
assert tools.call_tool("run_python", {"code": "print(6*7)"}, allow_local_code=True).strip() == "42"
# 4) Ollama injoignable -> message clair
config.OLLAMA_URL = "http://127.0.0.1:9"
assert "Ollama ne répond pas" in orchestrator.run(orchestrator.new_session(), "x")["reply"]
print("TOUS LES TESTS OK")
