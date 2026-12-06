src=open(__import__("os").path.join(__import__("os").path.dirname(__file__),"test_v5.py"),encoding="utf-8").read().split("# routeur")[0]
exec(src)
import types
from ryme import research
calls=[]
class FakeDDGS:
    def __init__(s,timeout=None): calls.append(("init",timeout))
    def text(s,q,region=None,max_results=None):
        calls.append((q,region,max_results))
        if "PANNE" in q: raise RuntimeError("réseau coupé")
        if "VIDE" in q: return []
        return [{"title":"Titre %d"%i,"href":"https://ex.org/%d"%i,"body":"Corps "+"x"*500} for i in range(4)]
m=types.ModuleType("ddgs"); m.DDGS=FakeDDGS; sys.modules["ddgs"]=m
# should_search
for q in ["Quel est le prix du bitcoin aujourd'hui ?","Qui a gagné la Coupe du monde 2022 ?"]: assert research.should_search(q),q
for q in ["Salut","merci !","/aide","oui","Lis le fichier notes.txt","Résume mon fichier","ok","[Fichier joint : a.pdf] résume"]: assert not research.should_search(q),q
config.AUTO_SEARCH=False; assert not research.should_search("Quel est le prix du bitcoin aujourd'hui ?"); config.AUTO_SEARCH=True
# mode rapide : résultats injectés, historique propre, sources demandées
orchestrator._FAST.update(t=0.0,ok=False); s=S()
evs=list(orchestrator.fast_stream(s,"Quel est le prix du bitcoin aujourd'hui ?"))
assert evs[0]["type"]=="tool" and evs[0]["name"]=="recherche web", evs[0]
last=SEEN[-1]["messages"][-1]["content"]
assert "Résultats de recherche web" in last and "https://ex.org/0" in last and "Sources :" in last
assert s.history[-2]["content"]=="Quel est le prix du bitcoin aujourd'hui ?"
assert calls[-1][1]=="fr-fr" and calls[-1][2]==config.SEARCH_RESULTS and ("init",config.SEARCH_TIMEOUT) in calls
assert "web" in SEEN[-1]["messages"][0]["content"]
# agent : résultats dans le message utilisateur
evs=list(orchestrator.run_stream(S(),"Qui est le président du Canada actuellement ?"))
assert evs[0]["type"]=="tool" and "recherche web"==evs[0]["name"]
assert "Résultats de recherche web" in SEEN[-1]["messages"][-1]["content"] and SEEN[-1].get("tools")
# panne : note + réponse quand même
evs=list(orchestrator.fast_stream(S(),"PANNE météo à Montréal demain ?"))
assert any(e["type"]=="note" and "sans internet" in e["text"] for e in evs) and evs[-1]["type"]=="done"
assert "Résultats" not in SEEN[-1]["messages"][-1]["content"]
evs=list(orchestrator.fast_stream(S(),"VIDE question sans résultat ici")); assert any(e["type"]=="note" for e in evs)
# désactivé par session
s=S(); s.web=False; n=len(calls); evs=list(orchestrator.fast_stream(s,"Quel est le prix du bitcoin aujourd'hui ?"))
assert evs[0]["type"]!="tool" and len(calls)==n
# pas de recherche pour salutations
n=len(calls); list(orchestrator.fast_stream(S(),"Bonjour")); assert len(calls)==n
from ryme import commands
s=S(); assert "désactivée" in commands.handle(s,"/web off")["reply"] and not s.web
assert "activée" in commands.handle(s,"/web on")["reply"] and s.web
commands.handle(s,"/web"); assert not s.web
print("TOUS LES TESTS V6 OK")
