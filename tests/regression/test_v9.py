src=open(__import__("os").path.join(__import__("os").path.dirname(__file__),"test_v5.py"),encoding="utf-8").read().split("# routeur")[0]
exec(src)
import pathlib, tempfile, types
from ryme import studio, router, research, orchestrator as orch
config.IMAGES_DIR=pathlib.Path(tempfile.mkdtemp())
# --- intention de création (langage naturel) ---
IMG=["Génère une image de garçon de 10 ans, style 2D, cheveux longs rouges, costume de football","dessine un chat orange","Crée un logo pour mon café","fais moi une illustration d'un dragon","peux-tu me donner une image de montagne ?","je veux un portrait de pirate","Une image finale de garçon de 10 ans dans un parc"]
VID=["Fais une vidéo d'une fusée","crée une animation de soleil","génère une vidéo d'un chat qui saute","Je veux un clip animé d'un robot"]
NO=["Quelle est la capitale du Canada ?","Explique comment faire un logo","Qu'est-ce qu'une image vectorielle ?","Salut","Lis le fichier notes.txt","pourquoi le ciel est bleu","résume ce texte [Fichier joint : a.pdf]","/image un chat"]
for q in IMG: assert router.studio_request(q) and router.studio_request(q)[0]=="image",q
for q in VID: assert router.studio_request(q) and router.studio_request(q)[0]=="video",q
for q in NO: assert router.studio_request(q) is None,q
assert not research.should_search(IMG[0]) and not research.should_search(VID[0]) and research.should_search("Quel est le prix du bitcoin aujourd'hui ?")
# --- réparation SVG tronqué / entouré de texte ---
OKS='<svg viewBox="0 0 800 600"><rect width="800" height="600" fill="#87ceeb"/><g><circle cx="400" cy="300" r="80" fill="#f5c9a0"/><rect x="350" y="380" width="100" height="120" fill="#d32f2f"/>'
r=studio.repair_svg("Voici :\n```svg\n"+OKS+"</g></svg>\n```\nBonne journée"); assert r.startswith("<svg") and r.endswith("</svg>")
r=studio.repair_svg("<think>x</think>"+OKS+'<ellipse cx="1" cy="1" rx="5" ry="5" fi'); assert studio.clean_svg(r)   # coupé en pleine balise
assert "</g></svg>" in r
try: studio.repair_svg("Désolé je ne sais pas dessiner"); raise SystemExit("x")
except ValueError: pass
# --- extraction JSON de scène (même tronquée) ---
SJ=json.dumps({"width":640,"height":360,"duration":4,"background":"#112233","objects":[{"type":"circle","x":1,"y":2,"r":3,"fill":"#fff","anim":[{"prop":"x","from":0,"to":9,"start":0,"end":2}]},{"type":"rect","x":5,"y":5,"w":5,"h":5}],"narration":[{"text":"Un rond bouge.","start":0}]})
v=studio.extract_scene("Voici la scène :\n```json\n"+SJ+"\n```"); assert len(v["objects"])==2
cut=SJ[:SJ.index('"type": "rect"') if '"type": "rect"' in SJ else SJ.index('{"type":"rect"')+12]
v=studio.extract_scene(cut); assert len(v["objects"])>=1 and studio.clean_scene(v)
v=studio.extract_scene(SJ.replace('}]}],"narration"','}]},],"narration"') if False else SJ); assert v["background"]=="#112233"
try: studio.extract_scene("pas de json ici"); raise SystemExit("x")
except ValueError: pass
# --- faux Ollama : file de réponses texte ---
Q=[]; SEENP=[]
class H3(http.server.BaseHTTPRequestHandler):
    def log_message(s,*a): pass
    def do_POST(s):
        body=json.loads(s.rfile.read(int(s.headers["Content-Length"]))); SEENP.append(body); c=Q.pop(0)
        lines=[{"message":{"role":"assistant","content":c[i:i+30]},"done":False} for i in range(0,len(c),30)]+[{"message":{"role":"assistant","content":""},"done":True}]
        raw="".join(json.dumps(l)+"\n" for l in lines).encode(); s.send_response(200); s.send_header("Content-Length",str(len(raw))); s.end_headers(); s.wfile.write(raw)
sv=http.server.HTTPServer(("127.0.0.1",0),H3); threading.Thread(target=sv.serve_forever,daemon=True).start(); config.OLLAMA_URL=f"http://127.0.0.1:{sv.server_port}"
tts_mod=__import__("ryme.tts",fromlist=["x"]); tts_mod.available=lambda:False
# image : réponse correcte du premier coup, sans outil ni recherche web
Q[:]=["Voici ton dessin ! ```svg\n"+OKS+"</g></svg>```"]; s=S()
evs=list(orch.studio_stream(s,"image",IMG[0])); d=evs[-1]
assert evs[0]["type"]=="tool" and d["type"]=="done" and d["mode"]=="studio" and d["reply"]=="Voici votre image." and d["images"][0].startswith("/files/images/") and d["images"][0].endswith(".svg")
p=SEENP[-1]; assert "tools" not in p and p["options"]["num_predict"]==config.STUDIO_TOKENS and p["model"]==config.MODEL and "UNIQUEMENT" in p["messages"][0]["content"] and IMG[0][:20] in p["messages"][1]["content"]
f=config.IMAGES_DIR/d["images"][0].split("/")[-1]; assert f.exists() and "<svg" in f.read_text(encoding="utf-8")
assert s.history[-1]["content"]=="Voici votre image."
# image : 1re réponse invalide (script) -> correction automatique
Q[:]=['<svg><script>alert(1)</script></svg>',OKS+"</g></svg>"]
evs=list(orch.studio_stream(S(),"image","un robot")); assert any(e["type"]=="note" for e in evs) and evs[-1]["images"]
assert "Erreur" in SEENP[-1]["messages"][-1]["content"] and "Balise interdite" in SEENP[-1]["messages"][-1]["content"]
# image : deux échecs -> message clair, pas d'image
Q[:]=["Je ne peux pas.","Toujours pas."]; evs=list(orch.studio_stream(S(),"image","un robot")); d=evs[-1]; assert d["images"]==[] and "pas réussi" in d["reply"] and "plus simple" in d["reply"]
# vidéo
Q[:]=["Voilà : "+SJ]; r=orch.run_studio(S(),"video","un rond qui bouge"); assert r["images"][0].endswith(".scene.json") and r["reply"].startswith("Voici votre vidéo.") and "Voix indisponible" in r["reply"] and "type" not in r
sc=json.loads((config.IMAGES_DIR/r["images"][0].split("/")[-1]).read_text(encoding="utf-8")); assert sc["audio"][0]["text"]=="Un rond bouge." and sc["audio"][0]["url"] is None
# vidéo tronquée par la limite de jetons
Q[:]=[SJ[:SJ.index('"narration"')-3]]; r=orch.run_studio(S(),"video","truc"); assert r["images"], r
# Ollama coupé
config.OLLAMA_URL="http://127.0.0.1:9"; r=orch.run_studio(S(),"image","x"); assert "Ollama ne répond pas" in r["reply"]
print("TOUS LES TESTS V9 OK")
