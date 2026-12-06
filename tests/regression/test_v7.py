src=open(__import__("os").path.join(__import__("os").path.dirname(__file__),"test_v5.py"),encoding="utf-8").read().split("# routeur")[0]
exec(src)
import pathlib, tempfile
from ryme import studio, tools, commands, research
config.IMAGES_DIR=pathlib.Path(tempfile.mkdtemp())
OK='<svg viewBox="0 0 800 600"><defs><linearGradient id="g"><stop offset="0" stop-color="#f90"/><stop offset="1" stop-color="#900"/></linearGradient></defs><rect width="800" height="600" fill="url(#g)"/><circle cx="400" cy="300" r="100" fill="#fff"><animate attributeName="r" from="80" to="120" dur="2s" repeatCount="indefinite"/></circle><text x="10" y="20">Salut é</text></svg>'
c=studio.clean_svg(OK); assert 'xmlns="http://www.w3.org/2000/svg"' in c and 'width="800"' in c and "<animate" in c
assert studio.clean_svg('<svg width="100" height="50"><rect width="5" height="5"/></svg>').count('viewBox="0 0 100 50"')==1
BAD=['<svg><script>alert(1)</script></svg>','<svg onload="x()"><rect/></svg>','<svg><rect onclick="x()"/></svg>','<svg><foreignObject/></svg>',
 '<svg><image href="http://evil/x.png"/></svg>','<svg><use href="http://evil/x.svg#a"/></svg>','<svg><rect fill="url(http://evil/a)"/></svg>',
 '<svg><style>@import url(http://evil);</style></svg>','<?xml version="1.0"?><!DOCTYPE svg [<!ENTITY a "b">]><svg/>','<svg><rect>','<html><svg/></html>','<svg><a href="javascript:alert(1)"><rect/></a></svg>','<svg><rect style="background:url(https://e/x)"/></svg>']
for b in BAD:
    try: studio.clean_svg(b); raise SystemExit("ACCEPTÉ: "+b)
    except ValueError: pass
assert "#g" in studio.clean_svg(OK) and studio.clean_svg('<svg viewBox="0 0 10 10"><use href="#a"/></svg>')
try: studio.clean_svg("<svg>"+"<g/>"*60000+"</svg>"); raise SystemExit("long accepté")
except ValueError: pass
# scène
sc=studio.clean_scene(studio.EXAMPLE); assert sc["objects"][1]["anim"][0]["ease"]=="inout" and sc["fps"]==30 and sc["duration"]==5.0
sc=studio.clean_scene("```json\n"+studio.EXAMPLE+"\n```"); assert len(sc["objects"])==3
assert studio.clean_scene({"width":99999,"height":1,"duration":999,"objects":[{"type":"circle","x":1,"y":2,"r":3}]})["width"]==1280
for bad in ["pas du json",{"objects":[]},{"objects":[{"type":"dragon"}]},{"objects":[{"type":"rect","fill":"url(x)"}]},{"objects":[{"type":"rect","anim":[{"prop":"hack","from":0,"to":1}]}]},
  {"objects":[{"type":"rect","anim":[{"prop":"x","from":0,"to":1,"start":3,"end":1}]}]},{"objects":[{"type":"rect","x":"abc"}]},{"objects":[{"type":"rect"}]*200},
  {"objects":[{"type":"rect","anim":[{"prop":"x","from":0,"to":1,"ease":"zig"}]}]},{"background":"javascript:1","objects":[{"type":"rect"}]}]:
    try: studio.clean_scene(bad); raise SystemExit("ACCEPTÉ: "+str(bad)[:60])
    except ValueError: pass
# outils
s=S()
r=tools.call_tool(s,"create_image",{"name":"Mon Logo !","svg":OK}); assert r.startswith("IMAGE_URL:/files/images/Mon_Logo.svg"), r
assert tools.call_tool(s,"create_image",{"name":"Mon Logo !","svg":OK}).startswith("IMAGE_URL:/files/images/Mon_Logo-2.svg")
assert (config.IMAGES_DIR/"Mon_Logo.svg").exists()
r=tools.call_tool(s,"create_video",{"name":"../../evil","scene":studio.EXAMPLE}); assert r.startswith("IMAGE_URL:/files/images/evil.scene.json"), r
assert not (config.IMAGES_DIR.parent/"evil.scene.json").exists()
r=tools.call_tool(s,"create_video",{"name":"obj","scene":{"objects":[{"type":"rect","x":1,"y":1,"w":5,"h":5}]}}); assert r.startswith("IMAGE_URL:")
r=tools.call_tool(s,"create_image",{"name":"x","svg":"<svg><script/></svg>"}); assert r.startswith("Erreur de l'outil create_image") and "Balise interdite" in r, r
assert not tools.needs_approval("create_image",s)
config.LITE=True; names=[x["function"]["name"] for x in tools.active_schemas()]; config.LITE=False; assert "create_image" in names and "create_video" in names and "generate_image" not in names
items=studio.creations(); assert {i["kind"] for i in items}=={"image","video"} and items[0]["url"].startswith("/files/images/")
# agents / commandes / routage
o=commands.handle(s,"/image un chat orange"); assert "agent Image 2D" in o["prompt"] and "un chat orange" in o["prompt"] and "create_image" in o["prompt"]
o=commands.handle(s,"/video une fusée"); assert "agent Vidéo 2D" in o["prompt"] and "une fusée" in o["prompt"] and '"objects"' in o["prompt"]
assert not research.should_search(o["prompt"])
for q in ["dessine un chat","fais une vidéo d'un soleil","crée un logo pour mon café","une animation de fusée"]: assert router.choose(S(),q)=="agent",q
# boucle agent : le modèle appelle create_image, l'événement done contient l'image
import ryme.orchestrator as orch
calls=[{"function":{"name":"create_image","arguments":{"name":"chat","svg":OK}}}]
seq=[{"message":{"role":"assistant","content":"","tool_calls":calls},"done":True},{"message":{"role":"assistant","content":"Voilà."},"done":True}]
class H2(http.server.BaseHTTPRequestHandler):
    def log_message(s,*a): pass
    def do_POST(s):
        body=json.loads(s.rfile.read(int(s.headers["Content-Length"]))); m=seq.pop(0)
        raw=(json.dumps({"message":m["message"],"done":False})+"\n"+json.dumps({"message":{"role":"assistant","content":""},"done":True})+"\n").encode()
        s.send_response(200); s.send_header("Content-Length",str(len(raw))); s.end_headers(); s.wfile.write(raw)
srv2=http.server.HTTPServer(("127.0.0.1",0),H2); threading.Thread(target=srv2.serve_forever,daemon=True).start(); config.OLLAMA_URL=f"http://127.0.0.1:{srv2.server_port}"
r=orch.run(S(),"[Studio 2D] Tu es l'agent Image 2D. Crée cette image : un chat"); assert r["images"] and r["images"][0].endswith("chat.svg"), r
print("TOUS LES TESTS V7 OK")
