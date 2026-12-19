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
def M(msg,**k): return Msg(message=msg,session_id="t",files=k.get("files",[]),auto_edits=None,mode=k.get("mode"),web=None)
from ryme import config
from ryme.media import service as media, pipeline
assert not config.LITE
subs=[]
media.submit=lambda kind,params,title="":(subs.append((kind,params)) or {"id":"j1","kind":kind})
media.can_run=lambda kind:True
s=main._sess("g")
imm,t,mode=main._prepare(s,M("Génère une image d'un renard roux")); assert imm and imm["mode"]=="atelier" and imm["job"]=="j1" and subs[-1][0]=="image",imm
imm,t,mode=main._prepare(s,M("/video une fusée qui décolle")); assert imm and subs[-1][0]=="video" and subs[-1][1]["prompt"]=="une fusée qui décolle" and subs[-1][1]["motion"] == "images"
imm,t,mode=main._prepare(s,M("dessine un chat en 2D")); assert imm is None and mode=="studio-image"   # 2D : reste sur le Studio vectoriel
media.can_run=lambda kind:False
imm,t,mode=main._prepare(s,M("Génère une image d'un renard")); assert imm is None and mode=="studio-image"   # modèles absents : repli 2D
# routes de l'Atelier
for r in ("/api/media/status","/api/media/submit","/api/media/jobs","/api/media/cancel","/api/media/library","/api/media/upload","/api/media/plan","/api/media/enhance","/api/media/remove","/api/media/forget"):
    assert any(p==r for (_,p) in main.app.routes),r
from ryme import tools
names=[x["function"]["name"] for x in tools.active_schemas()]
assert "generate_image" in names and "generate_video" in names
print("MAIN MEDIA OK")
