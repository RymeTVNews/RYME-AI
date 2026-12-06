src=open(__import__("os").path.join(__import__("os").path.dirname(__file__),"test_v5.py"),encoding="utf-8").read().split("# routeur")[0]
exec(src)
import pathlib, tempfile, wave, struct, math, subprocess, os
from ryme import studio, tools, tts, api
config.IMAGES_DIR=pathlib.Path(tempfile.mkdtemp())
def fake_wav(path, dur):
    with wave.open(str(path),"wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes(b"".join(struct.pack("<h",int(8000*math.sin(i/9))) for i in range(int(16000*dur))))
SC={"width":320,"height":180,"duration":4,"background":"#fff","voice":"homme","objects":[{"type":"rect","x":1,"y":1,"w":5,"h":5}],
    "narration":[{"text":"Première phrase.","start":0.5},{"text":"Deuxième phrase un peu plus longue.","start":1.0},"Troisième."]}
# validation
c=studio.clean_scene(SC); assert c["voice"]=="homme" and [n["start"] for n in c["narration"]]==[0.5,1.0,0.0] and c["narration"][2]["text"]=="Troisième."
for bad in [dict(SC,voice="robot"),dict(SC,narration=[{"text":"  "}]),dict(SC,narration="oui"),dict(SC,narration=[{"text":"a"}]*13),dict(SC,narration=[{"text":"a","start":"x"}])]:
    try: studio.clean_scene(bad); raise SystemExit("ACCEPTÉ")
    except ValueError: pass
assert studio.clean_scene(dict(SC,narration=[{"text":"x"*999}]))["narration"][0]["text"]=="x"*300
# voix simulée : planification séquentielle, durée étendue
calls=[]
def fsyn(text,out,voice=""):
    calls.append((text,voice)); d=1.0+0.5*len(calls); fake_wav(out,d); return tts.wav_duration(out)
tts.available=lambda:True; tts.synthesize=fsyn
n,notes=studio.save_video(SC,"Mon Film"); assert n=="Mon_Film.scene.json" and notes==[]
sc=json.loads((config.IMAGES_DIR/n).read_text(encoding="utf-8")); a=sc["audio"]
assert [x["text"] for x in a]==["Première phrase.","Deuxième phrase un peu plus longue.","Troisième."] and all(x["url"].startswith("/files/images/Mon_Film_voix") for x in a)
assert a[0]["start"]==0.5 and abs(a[0]["dur"]-1.5)<0.01
assert a[1]["start"]>=a[0]["start"]+a[0]["dur"] and a[2]["start"]>=a[1]["start"]+a[1]["dur"]          # jamais de chevauchement
assert sc["duration"]>=a[2]["start"]+a[2]["dur"] and sc["duration"]<=60
assert all((config.IMAGES_DIR/x["url"].split("/")[-1]).exists() for x in a) and all(v=="homme" for _,v in calls)
# panne au milieu : sous-titres sans voix pour la suite, et une seule remarque
calls.clear()
def fbad(text,out,voice=""):
    if len(calls)==1: raise tts.TtsError("aucune voix française installée")
    calls.append(1); fake_wav(out,1.0); return 1.0
tts.synthesize=fbad
n,notes=studio.save_video(SC,"Panne"); a=json.loads((config.IMAGES_DIR/n).read_text(encoding="utf-8"))["audio"]
assert a[0]["url"] and a[1]["url"] is None and a[2]["url"] is None and a[1]["dur"]>=1.5 and notes==["aucune voix française installée"]
r=tools.call_tool(S(),"create_video",{"name":"Panne2","scene":SC}); assert r.startswith("IMAGE_URL:") and "Voix indisponible" in r and "sous-titres" in r, r
# aucun moteur
tts.available=lambda:False
n,notes=studio.save_video(SC,"Muet"); sc=json.loads((config.IMAGES_DIR/n).read_text(encoding="utf-8")); assert notes and all(x["url"] is None for x in sc["audio"])
# sans narration : pas d'audio, durée inchangée
n,notes=studio.save_video({"objects":[{"type":"rect","x":1,"y":1}],"duration":3},"Sans"); sc=json.loads((config.IMAGES_DIR/n).read_text(encoding="utf-8")); assert "audio" not in sc and sc["duration"]==3 and notes==[]
# création : les .wav ne sont pas listés comme créations
assert all(not i["name"].endswith(".wav") for i in studio.creations())
# ---- moteur SAPI (commande PowerShell) simulé ----
import importlib; importlib.reload(tts)
tts._engine=lambda:"sapi"; seen={}
def fake_run(cmd,env=None,**k):
    seen.update(cmd=cmd,env=env)
    class R: returncode=0; stderr=""
    if seen.get("rc"): R.returncode=seen["rc"]; return R
    fake_wav(env["RYME_TTS_OUT"],0.8); return R
_real_run=subprocess.run; tts.subprocess.run=fake_run
out=config.IMAGES_DIR/"s.wav"; d=tts.synthesize("Bonjour   é\n'; rm -rf /",out,"femme")
assert abs(d-0.8)<0.01 and seen["cmd"][0]=="powershell" and "-Command" in seen["cmd"] and seen["env"]["RYME_TTS_GENDER"]=="Female"
assert seen["env"]["RYME_TTS_TEXT"]=="Bonjour é '; rm -rf /" and "rm -rf" not in seen["cmd"][-1]       # texte passé par variable d'environnement, jamais dans la commande
assert "System.Speech" in seen["cmd"][-1] and "fr*" in seen["cmd"][-1]
tts.synthesize("a",out,"homme"); assert seen["env"]["RYME_TTS_GENDER"]=="Male"; tts.synthesize("a",out,""); assert seen["env"]["RYME_TTS_GENDER"]==""
seen["rc"]=3
try: tts.synthesize("a",out); raise SystemExit("rc3")
except tts.TtsError as e: assert "voix française" in str(e)
seen["rc"]=1
try: tts.synthesize("a",out); raise SystemExit("rc1")
except tts.TtsError as e: assert "échoué" in str(e)
try: tts.synthesize("   ",out); raise SystemExit("vide")
except tts.TtsError: pass
tts._engine=lambda:None
try: tts.synthesize("a",out); raise SystemExit("none")
except tts.TtsError as e: assert "aucun moteur" in str(e)
subprocess.run=_real_run
# ---- MP4 (ffmpeg réel du sandbox) ----
w=os.path.join(tempfile.mkdtemp(),"a.webm")
subprocess.run(["ffmpeg","-y","-loglevel","error","-f","lavfi","-i","color=c=red:s=401x201:d=1","-f","lavfi","-i","sine=d=1","-c:v","libvpx","-c:a","libopus","-shortest",w],check=True)
mp4=api.to_mp4(open(w,"rb").read()); assert mp4[4:8]==b"ftyp" and len(mp4)>500
p=os.path.join(tempfile.mkdtemp(),"o.mp4"); open(p,"wb").write(mp4)
info=subprocess.run(["ffprobe","-v","error","-show_entries","stream=codec_name,width,height","-of","csv=p=0",p],capture_output=True,text=True).stdout; assert "h264" in info and "aac" in info and "400,200" in info.replace("\n",","), info
for bad,msg in [(b"","vide"),(b"pas une video","échoué")]:
    try: api.to_mp4(bad); raise SystemExit("mp4 accepté")
    except ValueError as e: assert msg in str(e),e
config.ffmpeg_path=lambda:None
try: api.to_mp4(b"x"*10); raise SystemExit("sans ffmpeg")
except ValueError as e: assert "ffmpeg n'est pas installé" in str(e)
print("TOUS LES TESTS V8 OK")
