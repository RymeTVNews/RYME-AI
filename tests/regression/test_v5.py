import re
src = open(__import__("os").path.join(__import__("os").path.dirname(__file__),"test_v4.py"), encoding="utf-8").read()
head = src.split("# ---- faux Ollama")[0]
exec(head)
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__)))))
from ryme import config, router, orchestrator, session
# faux Ollama minimal
SEEN=[]; TAGS={"models":[{"name":"qwen3:1.7b"}]}; REPLY=["Bonjour ! ","Ça va."]
class H(http.server.BaseHTTPRequestHandler):
    def log_message(s,*a): pass
    def do_GET(s):
        b=json.dumps(TAGS).encode(); s.send_response(200); s.send_header("Content-Length",str(len(b))); s.end_headers(); s.wfile.write(b)
    def do_POST(s):
        body=json.loads(s.rfile.read(int(s.headers["Content-Length"]))); SEEN.append(body)
        lines=[{"message":{"role":"assistant","content":c},"done":False} for c in REPLY]+[{"message":{"role":"assistant","content":""},"done":True}]
        raw="".join(json.dumps(l)+"\n" for l in lines).encode()
        s.send_response(200); s.send_header("Content-Length",str(len(raw))); s.end_headers(); s.wfile.write(raw)
srv=http.server.HTTPServer(("127.0.0.1",0),H); threading.Thread(target=srv.serve_forever,daemon=True).start()
config.OLLAMA_URL=f"http://127.0.0.1:{srv.server_port}"
config.FAST_MODEL="qwen3:1.7b"; config.MODEL="qwen3:4b"
def S():
    s=session.Session(); return s
# routeur
s=S()
for q in ["Salut, ça va ?","Explique la photosynthèse","Quelle est la capitale du Canada ?"]: assert router.choose(s,q)=="rapide",q
for q in ["Lis le fichier notes.txt","cherche sur le web la météo","crée un script python","lance la commande dir","corrige mon code","ouvre le dossier projet"]: assert router.choose(s,q)=="agent",q
assert router.choose(s,"salut",has_files=True)=="agent"
assert router.choose(s,"salut",forced_agent=True)=="agent"
s.mode="rapide"; assert router.choose(s,"lis a.txt")=="rapide"
s.mode="agent"; assert router.choose(s,"salut")=="agent"
s.mode="auto"; s.pending=[{"x":1}]; assert router.choose(s,"salut")=="agent"
# mode rapide
orchestrator._FAST.update(t=0.0,ok=False)
s=S(); evs=list(orchestrator.fast_stream(s,"Salut"))
assert [e["type"] for e in evs]==["token","token","done"], evs
d=evs[-1]; assert d["mode"]=="rapide" and d["reply"]=="Bonjour ! Ça va." and d["streamed"]
p=SEEN[-1]; assert p["model"]=="qwen3:1.7b" and "tools" not in p and p["options"]["num_ctx"]==2048 and p["options"]["num_predict"]==config.MAX_TOKENS and p["keep_alive"]
sysm=p["messages"][0]["content"]; assert "français" in sysm and "court" in sysm
assert s.history[-1]=={"role":"assistant","content":"Bonjour ! Ça va."} and s.history[-2]["role"]=="user"
# historique transmis, commence par user
list(orchestrator.fast_stream(s,"Et toi ?")); roles=[m["role"] for m in SEEN[-1]["messages"]]
assert roles==["system","user","assistant","user"], roles
# modèle rapide absent -> repli + note une seule fois
TAGS["models"]=[{"name":"qwen3:4b"}]; orchestrator._FAST.update(t=0.0,ok=False)
s=S(); evs=list(orchestrator.fast_stream(s,"Salut")); assert evs[0]["type"]=="note" and "ollama pull qwen3:1.7b" in evs[0]["text"]
assert SEEN[-1]["model"]=="qwen3:4b"
evs=list(orchestrator.fast_stream(s,"Encore")); assert evs[0]["type"]!="note"
# run_fast non streaming + prompt système agent en français
r=orchestrator.run_fast(S(),"Salut"); assert r["mode"]=="rapide" and "type" not in r
assert "TOUJOURS en français" in config.system_prompt(config.WORKSPACE)
# commandes
from ryme import commands
s=S(); out=commands.handle(s,"/rapide"); assert s.mode=="rapide" and "rapide" in out["reply"].lower()
commands.handle(s,"/agent"); assert s.mode=="agent"; commands.handle(s,"/auto"); assert s.mode=="auto"
print("TOUS LES TESTS V5 OK")
