src=open(__import__("os").path.join(__import__("os").path.dirname(__file__),"test_v9.py"),encoding="utf-8").read().split("# --- faux Ollama")[0]
exec(src)
from ryme import orchestrator as orch, attachments, vision
import base64
# --- nettoyage de la « réflexion » ---
C=orch._clean
assert C("<think>blah</think>Bonjour")=="Bonjour"
assert C("The function calls might not be needed here because...\n</think>\nVoici votre image.")=="Voici votre image."   # réflexion + </think> orphelin
assert C("Réponse <think>coupée en plein ra")=="Réponse"                                                              # bloc non fermé
assert C("<think>a</think><think>b</think>Ok")=="Ok" and C("Rien à retirer")=="Rien à retirer" and C(None)==""
# ThinkFilter en continu inchangé
f=orch._ThinkFilter(); assert "".join(f.feed(x) for x in ["<thi","nk>x</th","ink>Salut"])=="Salut"
# /no_think ajouté pour qwen3, sans doublon, pas pour les autres modèles
p=orch._payload([{"role":"system","content":"Sys"},{"role":"user","content":"Hi"}],False,True,"qwen3:4b")
assert p["messages"][0]["content"]=="Sys /no_think" and p["messages"][1]["content"]=="Hi" and p["think"] is False
assert orch._payload([{"role":"system","content":"Sys /no_think"}],False,True,"qwen3:4b")["messages"][0]["content"]=="Sys /no_think"
assert orch._payload([{"role":"system","content":"Sys"}],False,True,"llama3")["messages"][0]["content"]=="Sys"
config.THINK=True; assert orch._payload([{"role":"system","content":"Sys"}],False,True,"qwen3:4b")["messages"][0]["content"]=="Sys"; config.THINK=False
# --- demandes avec fichier joint ---
for q in ["Transforme cet avatar en dessin 2D","fais une image à partir de cette photo","redessine ce personnage en style 2D"]: assert router.studio_request(q)[0]=="image",q
# référence : vision indisponible -> remarque ; vision disponible -> description
png=base64.b64encode(b"\x89PNG\r\n\x1a\n"+b"0"*50).decode()
vision.describe=lambda data:"(Aucun modèle de vision installé, l'image n'est pas décrite. Pour l'activer, ouvrez cmd et tapez : ollama pull moondream)"
ref,note=attachments.reference_text([{"name":"avatar.png","data":png}]); assert ref=="" and "non analysée" in note and "moondream" in note
vision.describe=lambda data:"Description automatique de l'image (en anglais) :\nA boy with long red hair wearing a football jersey."
ref,note=attachments.reference_text([{"name":"avatar.png","data":png}]); assert "red hair" in ref and note==""
ref,note=attachments.reference_text([{"name":"x.png","data":"%%%"},{"name":"y.txt","data":base64.b64encode(b"hello").decode()}]); assert ref=="hello"
print("TOUS LES TESTS V10 OK")
