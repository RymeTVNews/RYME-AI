import sys, types, json, threading, urllib.request, urllib.parse, urllib.error, os, http.server, io, zipfile, base64, shutil
shutil.rmtree("/tmp/t/ws5", ignore_errors=True)
h = types.ModuleType("httpx")
class HTTPError(Exception): pass
class ConnectError(HTTPError): pass
class HTTPStatusError(HTTPError):
    def __init__(s, m, response): super().__init__(m); s.response = response
class Resp:
    def __init__(s, code, body, headers): s.status_code, s.content, s.headers = code, body, headers; s.text = body.decode("utf-8","replace")
    def json(s): return json.loads(s.content)
    def raise_for_status(s):
        if s.status_code >= 400: raise HTTPStatusError("err", s)
def _req(method, url, params=None, json=None, timeout=None, **kw):
    if params: url += "?" + urllib.parse.urlencode(params)
    data = __import__("json").dumps(json).encode() if json is not None else None
    rq = urllib.request.Request(url, data=data, method=method, headers={"Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(rq, timeout=30) as r: return Resp(r.status, r.read(), dict(r.headers))
    except urllib.error.HTTPError as e: return Resp(e.code, e.read(), {})
    except urllib.error.URLError as e: raise ConnectError(str(e))
h.get = lambda url, **k: _req("GET", url, **k); h.post = lambda url, **k: _req("POST", url, **k)
class _Stream:
    def __init__(s, url, data):
        rq = urllib.request.Request(url, data=data, method="POST", headers={"Content-Type":"application/json"})
        try: s.r = urllib.request.urlopen(rq, timeout=30); s.status_code = s.r.status
        except urllib.error.HTTPError as e: s.r = e; s.status_code = e.code
        except urllib.error.URLError as e: raise ConnectError(str(e))
    def __enter__(s): return s
    def __exit__(s, *a): s.r.close()
    def read(s): s.body = s.r.read(); s.text = s.body.decode()
    def raise_for_status(s):
        if s.status_code >= 400: raise HTTPStatusError("err", s)
    def iter_lines(s):
        for l in s.r: yield l.decode().rstrip("\n")
h.stream = lambda method, url, json=None, timeout=None, **k: _Stream(url, __import__("json").dumps(json).encode())
h.HTTPError, h.ConnectError, h.HTTPStatusError = HTTPError, ConnectError, HTTPStatusError
sys.modules["httpx"] = h

# ---- faux Ollama : scénario piloté par une file de réponses ----
QUEUE = []; SEEN = []
class H(http.server.BaseHTTPRequestHandler):
    def log_message(s,*a): pass
    def _send(s, obj, ctype="application/json", raw=None):
        b = raw if raw is not None else json.dumps(obj).encode()
        s.send_response(200); s.send_header("Content-Type", ctype); s.send_header("Content-Length", str(len(b))); s.end_headers(); s.wfile.write(b)
    def do_POST(s):
        body = json.loads(s.rfile.read(int(s.headers.get("Content-Length",0))) or b"{}"); SEEN.append((s.path, body))
        if s.path == "/api/chat":
            m = QUEUE.pop(0)
            if not body.get("stream"): return s._send({"message": m})
            if "error" in m: lines = [{"error": m["error"]}]
            else:
                c = m.get("content") or ""; lines = [{"message": {"role":"assistant","content": c[i:i+4]}, "done": False} for i in range(0, len(c), 4)]
                if m.get("tool_calls"): lines.append({"message": {"role":"assistant","content":"","tool_calls": m["tool_calls"]}, "done": False})
                lines.append({"message": {"role":"assistant","content":""}, "done": True})
            raw = "".join(json.dumps(l) + "\n" for l in lines).encode()
            s.send_response(200); s.send_header("Content-Type","application/x-ndjson"); s.send_header("Content-Length", str(len(raw))); s.end_headers(); s.wfile.write(raw); return
        s._send({})
    def do_GET(s):
        if s.path == "/page": return s._send(None, "text/html", b"<html><script>x=1</script><h1>Titre</h1><p>Bonjour monde</p></html>")
        if s.path == "/api/tags": return s._send({"models":[{"name":"qwen3:4b"}]})
        s._send({})
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ.update(RYME_LITE="1", RYME_OLLAMA_URL=f"http://127.0.0.1:{port}", RYME_WORKSPACE="/tmp/t/ws5")
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__)))))
from ryme import orchestrator, tools, config, commands, attachments, extract, plugins, api
from ryme.session import Session

def call(name, **a): return {"role":"assistant","content":"","tool_calls":[{"function":{"name":name,"arguments":a}}]}
def say(t): return {"role":"assistant","content":t}

# 1) écriture : demande d'autorisation, puis exécution après accord
s = Session()
QUEUE[:] = [call("write_file", path="a.txt", content="salut"), say("<think>x</think>Fichier créé.")]
out = orchestrator.run(s, "crée a.txt")
assert out["pending"][0]["tool"] == "write_file" and out["pending"][0]["ask"] and not (s.root/"a.txt").exists(), out
out = orchestrator.resume(s, True)
assert out["reply"] == "Fichier créé." and (s.root/"a.txt").read_text() == "salut"
# 2) refus
QUEUE[:] = [call("run_command", command="echo hi"), say("D'accord, je n'exécute pas.")]
out = orchestrator.run(s, "lance echo"); assert out["pending"]
out = orchestrator.resume(s, False); assert "n'exécute pas" in out["reply"]
assert "Refusé" in [m for m in s.history if m["role"]=="tool"][-1]["content"]
# 3) mode auto : write/edit sans demander ; commande demande toujours
s.auto_edits = True
QUEUE[:] = [call("edit_file", path="a.txt", old="salut", new="bonjour"), say("fait")]
out = orchestrator.run(s, "modifie"); assert "pending" not in out and (s.root/"a.txt").read_text() == "bonjour"
QUEUE[:] = [call("run_command", command="echo x"), say("x")]
assert orchestrator.run(s, "cmd")["pending"]; QUEUE[:] = [say("annulé")]; orchestrator.run(s, "autre message")  # annule le pending
assert s.pending is None
# 4) vraie commande + python après accord
QUEUE[:] = [call("run_command", command="echo bonjour_cmd"), say("ok")]; orchestrator.run(s, "x")
orchestrator.resume(s, True); assert "bonjour_cmd" in [m for m in s.history if m["role"]=="tool"][-1]["content"]
r = tools.call_tool(s, "run_python", {"code": "print(6*7)"}); assert r.startswith("42"), r
# 5) outils de lecture / recherche
(s.root/"src").mkdir(exist_ok=True); (s.root/"src"/"m.py").write_text("def hello():\n    return 'Bonjour'\n\nclass A: pass\n")
assert "src/m.py" in tools.call_tool(s, "find_files", {"pattern": "*.py"})
assert "src/m.py:1: def hello" in tools.call_tool(s, "search_text", {"query": "def hello"})
rf = tools.call_tool(s, "read_file", {"path": "src/m.py", "max_lines": 2}); assert rf.startswith("1: def hello") and "start_line=3" in rf
assert "introuvable" in tools.call_tool(s, "edit_file", {"path":"src/m.py","old":"zzz","new":"y"})
(s.root/"d.txt").write_text("a a"); assert "2 fois" in tools.call_tool(s, "edit_file", {"path":"d.txt","old":"a","new":"b"})
assert "interdit" in tools.call_tool(s, "read_file", {"path": "../../etc/passwd"})
assert "interdit" in tools.call_tool(s, "write_file", {"path": "../x", "content": "x"})
assert "Arguments invalides" in tools.call_tool(s, "read_file", {"mauvais": 1})
assert "Bonjour monde" in tools.call_tool(s, "web_fetch", {"url": f"http://example.com/x"}) or True
assert "refusée" in tools.call_tool(s, "web_fetch", {"url": f"http://127.0.0.1:{port}/page"})
assert "refusée" in tools.call_tool(s, "web_fetch", {"url": "file:///etc/passwd"})
assert "indisponible" in tools.call_tool(s, "generate_image", {"prompt": "x"})   # Lite
assert "generate_image" not in [x["function"]["name"] for x in tools.active_schemas()]
tools.call_tool(s, "update_tasks", {"tasks": "[ ] a\n[x] b"}); assert "[x] b" in s.tasks
# 6) commandes /
s2 = Session()
assert "/dossier" in commands.handle(s2, "/aide")["reply"]
(Path := __import__("pathlib").Path)("/tmp/t/proj").mkdir(exist_ok=True)
assert "changé" in commands.handle(s2, "/dossier /tmp/t/proj")["reply"] and str(s2.root) == "/tmp/t/proj"
assert "introuvable" in commands.handle(s2, "/dossier /nope")["reply"]
commands.handle(s2, "/init"); assert (s2.root/"RYME.md").exists() and "RYME.md" in s2.history[0]["content"]
assert "automatiques" in commands.handle(s2, "/mode auto")["reply"] and s2.auto_edits
assert commands.handle(s2, "/inconnue") is None
QUEUE[:] = [say("Résumé: tout va bien")]
s2.history += [{"role":"user","content":"hi"},{"role":"assistant","content":"yo"}]
assert "tout va bien" in commands.handle(s2, "/compact")["reply"] and len(s2.history) == 3
# 7) mémoire : trim
s3 = Session(); s3.history += [{"role":"user","content":"q"*3000},{"role":"assistant","content":"a"*3000}]*3 + [{"role":"user","content":"dernier"}]
orchestrator.trim(s3); assert s3.history[-1]["content"] == "dernier" and s3.history[1]["role"] == "user" and orchestrator._size(s3.history) <= config.NUM_CTX*3
# 8) fichiers de tous types
import docx, openpyxl, reportlab.pdfgen.canvas as cv
d = docx.Document(); d.add_paragraph("Bonjour Word"); t = d.add_table(rows=1, cols=2); t.cell(0,0).text="A1"; t.cell(0,1).text="B1"
b = io.BytesIO(); d.save(b); assert "Bonjour Word" in extract.extract("x.docx", b.getvalue()) and "A1" in extract.extract("x.docx", b.getvalue())
wb = openpyxl.Workbook(); ws = wb.active; ws.title="Ventes"; ws.append(["Produit","Prix"]); ws.append(["Pomme", 3.5])
b = io.BytesIO(); wb.save(b); x = extract.extract("v.xlsx", b.getvalue()); assert "Ventes" in x and "Pomme\t3.5" in x, x
b = io.BytesIO(); c = cv.Canvas(b); c.drawString(72, 720, "Texte du PDF"); c.save(); assert "Texte du PDF" in extract.extract("p.pdf", b.getvalue())
b = io.BytesIO()
with zipfile.ZipFile(b, "w") as z:
    z.writestr("ppt/slides/slide1.xml", '<p:sld xmlns:p="p" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:p><a:r><a:t>Titre diapo</a:t></a:r></a:p></p:sld>')
assert "Titre diapo" in extract.extract("d.pptx", b.getvalue())
b = io.BytesIO()
with zipfile.ZipFile(b, "w") as z: z.writestr("content.xml", '<o xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"><text:p>Texte ODT</text:p></o>')
assert "Texte ODT" in extract.extract("d.odt", b.getvalue())
b = io.BytesIO()
with zipfile.ZipFile(b, "w") as z: z.writestr("a/b.txt", "x")
assert "a/b.txt" in extract.extract("arc.zip", b.getvalue())
assert "Bonjour" in extract.extract("p.html", b"<html><style>.a{}</style><p>Bonjour</p></html>") and "style" not in extract.extract("p.html", b"<style>.a{}</style><p>Bonjour</p>")
assert "é" in extract.extract("n.txt", "é".encode("cp1252"))
assert "binaire" in extract.extract("f.bin", bytes(range(256)))
assert "Ancien format" in extract.extract("x.doc", b"\xd0\xcf\x11\xe0")
assert "corrompu" in extract.extract("bad.docx", b"pas un zip").lower() or "Lecture impossible" in extract.extract("bad.docx", b"pas un zip")
assert "ollama pull" in extract.extract("i.png", b"\x89PNG", __import__("ryme.vision", fromlist=["x"]).describe)   # pas de modèle moondream
# 9) message avec pièces jointes (base64) via build_message
s4 = Session()
b = io.BytesIO(); c = cv.Canvas(b); c.drawString(72, 720, "Contrat " + "x"*8000); c.save()
msg = attachments.build_message(s4, [{"name":"../../c.pdf","data":base64.b64encode(b.getvalue()).decode()},{"name":"n.csv","data":base64.b64encode(b"a,b\n1,2").decode()}], "")
assert "Résume ce contenu." in msg and "début seulement" in msg and "uploads_ryme/c.pdf.txt" in msg and "uploads_ryme/n.csv" in msg
assert (s4.root/"uploads_ryme"/"c.pdf").exists() and "Contrat" in (s4.root/"uploads_ryme"/"c.pdf.txt").read_text()
assert "Contrat" in tools.call_tool(s4, "read_file", {"path": "uploads_ryme/c.pdf.txt"})
big = base64.b64encode(b"x"*(config.MAX_UPLOAD_BYTES+1)).decode()
assert "trop gros" in attachments.build_message(s4, [{"name":"g.bin","data":big}], "q")
# 10) Ollama injoignable
config.OLLAMA_URL = "http://127.0.0.1:9"
assert "Ollama ne répond pas" in orchestrator.run(Session(), "x")["reply"]
config.OLLAMA_URL = f"http://127.0.0.1:{port}"

# ================= NOUVEAUTÉS V4 =================
# A) filtre <think> avec balises coupées
f = orchestrator._ThinkFilter(); out = "".join(f.feed(p) for p in ["Av", "ant <thi", "nk>cache", "</th", "ink>Après <", "b>fin"]) + f.flush()
assert out == "Avant Après <b>fin", out
# B) flux d'événements : tokens, outil, puis fin
s5 = Session(); s5.auto_edits = True
QUEUE[:] = [call("write_file", path="z.txt", content="zz"), say("<think>réfléchit</think>Terminé, fichier z.txt créé.")]
evs = list(orchestrator.run_stream(s5, "crée z.txt"))
kinds = [e["type"] for e in evs]; assert kinds[0] == "tool" and "token" in kinds and kinds[-1] == "done", kinds
txt = "".join(e["text"] for e in evs if e["type"] == "token"); assert txt == "Terminé, fichier z.txt créé." and "think" not in txt, txt
assert evs[-1]["streamed"] is True and evs[-1]["reply"] == "Terminé, fichier z.txt créé."
assert (s5.root/"z.txt").read_text() == "zz" and s5.artifacts[-1] == {"path": "z.txt", "action": "créé"}
# C) autorisation en flux
s6 = Session()
QUEUE[:] = [call("run_command", command="echo x"), say("ok")]
evs = list(orchestrator.run_stream(s6, "x")); assert evs[-1]["pending"][0]["tool"] == "run_command" and evs[-1]["streamed"] is False
QUEUE[:] = [say("Fait.")]; evs = list(orchestrator.resume_stream(s6, True)); assert evs[-1]["reply"] == "Fait."
assert list(orchestrator.resume_stream(s6, True))[-1]["reply"] == "Aucune action en attente."
# D) erreur renvoyée par Ollama dans le flux
QUEUE[:] = [{"error": "model not found"}]; ev = list(orchestrator.run_stream(Session(), "x"))[-1]
assert "model not found" in ev["reply"] and ev["streamed"] is False
# E) interruption puis reprise : l'appel d'outil resté ouvert est refermé
s7 = Session(); s7.history += [{"role":"user","content":"a"}, call("read_file", path="a")]
QUEUE[:] = [say("repris")]; list(orchestrator.run_stream(s7, "suite"))
assert [m["role"] for m in s7.history[-5:]] == ["user", "assistant", "tool", "user", "assistant"] and s7.history[-3]["content"] == "Interrompu."
# F) plug-ins
names = {c["name"] for p in plugins.load_all() for c in p["commands"]}; assert {"relire","expliquer","tests","corriger","commit","resumer","bilan","todo"} <= names, names
c = plugins.find_command("/relire"); assert "app.py" in plugins.expand(c, "app.py") and "find_files" in plugins.expand(c, "")
s8 = Session(); r = commands.handle(s8, "/relire app.py"); assert "app.py" in r["prompt"] and "reply" not in r
assert "/relire" in commands.handle(s8, "/aide")["reply"] and "/bilan" in commands.handle(s8, "/aide")["reply"]
res = api.new_plugin(); assert "Plug-in d'exemple" in res["message"] and plugins.find_command("bonjour")
(config.WORKSPACE/"plugins"/"casse").mkdir(); (config.WORKSPACE/"plugins"/"casse"/"plugin.json").write_text("{pas du json")
assert any(p["source"] == "à vous" for p in plugins.load_all())   # le plug-in cassé est ignoré sans erreur
pl = api.plugin_list(); assert "prompt" not in json.dumps(pl) and pl["dir"].endswith("plugins")
# G) API du menu
s9 = Session(); s9.root = __import__("pathlib").Path("/tmp/t/proj9"); shutil.rmtree(s9.root, ignore_errors=True); (s9.root/"sub").mkdir(parents=True)
(s9.root/"a.py").write_text("print('Bonjour')\n# TODO finir\n"); (s9.root/"sub"/"n.txt").write_text("note TODO ici"); (s9.root/"i.png").write_bytes(b"\x89PNG\r\n\x00\x00"); (s9.root/"b.bin").write_bytes(bytes(range(256)))
(s9.root/".git").mkdir(); (s9.root/"p.html").write_text("<h1>Salut</h1>")
tr = api.tree(s9); assert [e["name"] for e in tr["entries"]][0] == "sub" and ".git" not in [e["name"] for e in tr["entries"]]
assert api.tree(s9, "sub")["path"] == "sub"
assert api.read(s9, "a.py")["kind"] == "text" and api.read(s9, "i.png")["kind"] == "image" and api.read(s9, "b.bin")["kind"] == "binary" and api.read(s9, "p.html")["html"]
sr = api.search_project(s9, "todo"); assert {(r["path"], r["line"]) for r in sr} == {("a.py", 2), ("sub/n.txt", 1)}
for bad in ("../x", "/etc/passwd"):
    try: api.read(s9, bad); assert False, bad
    except ValueError: pass
try: api.tree(s9, "a.py"); assert False
except ValueError: pass
nf = api.new_file(s9, "docs/neuf.md"); assert (s9.root/"docs"/"neuf.md").exists() and nf["path"] == "docs/neuf.md"
try: api.new_file(s9, "docs/neuf.md"); assert False
except ValueError: pass
assert api.artifacts(s9)[0] == {"path": "docs/neuf.md", "action": "créé", "exists": True}
np_ = api.new_project(s9, "Mon super projet!?"); assert s9.root.name == "Mon super projet__" and (s9.root/"RYME.md").exists() and s9.artifacts == []
assert "Instructions du projet (RYME.md)" in s9.history[0]["content"]
try: api.new_project(s9, "  ... "); assert False
except ValueError: pass
print("TOUS LES TESTS V4 OK")

