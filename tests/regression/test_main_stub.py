src=open(__import__("os").path.join(__import__("os").path.dirname(__file__),"test_v5.py"),encoding="utf-8").read().split("# routeur")[0]
exec(src)
import types
# faux fastapi / pydantic minimal pour importer main.py et tester le câblage
def mod(name,**kw):
    m=types.ModuleType(name); m.__dict__.update(kw); sys.modules[name]=m; return m
class App:
    def __init__(s,**k): s.routes={}
    def _d(s,method):
        def deco(path):
            def w(fn): s.routes[(method,path)]=fn; return fn
            return w
        return deco
    def __getattr__(s,n):
        if n in("get","post"): return s._d(n)
        raise AttributeError(n)
    def mount(s,*a,**k): pass
class HTTPException(Exception):
    def __init__(s,status_code=500,detail=""): s.status_code,s.detail=status_code,detail
mod("fastapi",FastAPI=App,HTTPException=HTTPException,Request=object)
mod("fastapi.concurrency",run_in_threadpool=None); mod("fastapi.responses",FileResponse=object,Response=object,StreamingResponse=lambda it,media_type=None:list(it()))
mod("fastapi.staticfiles",StaticFiles=lambda **k:None)
class BM:
    def __init__(s,**k):
        for n,v in type(s).__dict__.get("__annotations__",{}).items(): setattr(s,n,k.get(n,getattr(type(s),n,None)))
    def model_dump(s): return dict(s.__dict__)
mod("pydantic",BaseModel=BM)
sys.path.insert(0,__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__)))))
from ryme import main, session, orchestrator as orch
Msg=main.Msg
tracks=[]
orch.studio_stream=lambda s,k,t: iter([{"type":"done","reply":"ok "+k,"images":[],"streamed":False,"mode":"studio","_t":t}])
orch.run_studio=lambda s,k,t:{"reply":"ok "+k+":"+t,"images":[],"mode":"studio"}
orch.run_fast=lambda s,t:{"reply":"fast","images":[],"mode":"rapide"}
orch.run=lambda s,t:{"reply":"agent","images":[],"mode":"agent"}
def M(msg,**k): return Msg(message=msg,session_id="t",files=k.get("files",[]),auto_edits=None,mode=k.get("mode"),web=None)
s=main._sess("t")
for text,kind in [("Génère une image de garçon de 10 ans","image"),("/image un chat","image"),("/video une fusée","video"),("/vidéo une fusée","video"),("fais une vidéo d'un robot","video")]:
    imm,t,mode=main._prepare(s,M(text)); assert imm is None and mode=="studio-"+kind,(text,mode)
imm,t,mode=main._prepare(s,M("/image un chat")); assert t=="un chat"
imm,t,mode=main._prepare(s,M("/image")); assert t=="" and mode=="studio-image"
imm,t,mode=main._prepare(s,M("Salut")); assert mode=="rapide"
imm,t,mode=main._prepare(s,M("lis le fichier a.txt")); assert mode=="agent"
imm,t,mode=main._prepare(s,M("/rapide")); assert imm and "rapide" in imm["reply"]
r=main.chat(M("dessine un chat orange")); assert "ok image:dessine un chat orange" in str(r), r
from ryme import attachments
class F:
    def __init__(s,n): s.n=n
    def model_dump(s): return {"name":s.n,"data":"x"}
attachments.reference_text=lambda files:("A boy with red hair","")
imm,t,mode=main._prepare(s,M("Transforme cet avatar en dessin 2D",files=[F("a.png")])); assert mode=="studio-image" and "Référence (image jointe) : A boy with red hair" in t and s.studio_note==""
attachments.reference_text=lambda files:("","Image jointe non analysée : modèle de vision absent")
imm,t,mode=main._prepare(s,M("Transforme cet avatar en dessin 2D",files=[F("a.png")])); assert mode=="studio-image" and "Référence" not in t and "non analysée" in s.studio_note
imm,t,mode=main._prepare(s,M("Résume ce fichier",files=[F("a.txt")])); assert mode=="agent"
print("MAIN STUB OK")
