"""Test de bout en bout du moteur média avec un faux ComfyUI et un faux Ollama (vrai ffmpeg)."""
import os
import sys
import tempfile
import time
from pathlib import Path

TMP = Path(tempfile.mkdtemp())
os.environ.update(RYME_WORKSPACE=str(TMP / "ws"), RYME_COMFY_DIR=str(TMP / "ComfyUI"), RYME_ENCODER="cpu", RYME_VIDEO_TIER="standard")
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
import fake_servers as FS  # noqa: E402
from ryme import config  # noqa: E402
from ryme.media import models as M, pipeline as P, storyboard, enhance, montage  # noqa: E402
from ryme.media.comfy_client import ComfyClient, ComfyError  # noqa: E402

comfy = FS.Comfy(TMP)
ollama = FS.Ollama(lambda b: '{"title":"Renard","scenes":[{"prompt":"a red fox in snow, slow pan","narration":"Un renard traverse la neige."},{"prompt":"fox close-up","narration":"Il s\'arrête et regarde."}]}'
                   if "storyboard" in b["messages"][0]["content"] else "A cinematic photo of a fox")
config.OLLAMA_URL = ollama.url
P.client.url = comfy.url


def install_models():
    for f in M.FILES:
        p = M.path_of(f)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "wb") as fh:
            fh.truncate(2_000_000)


def wait(job, t=60):
    t0 = time.time()
    while job["status"] in ("en_attente", "en_cours"):
        assert time.time() - t0 < t, job
        time.sleep(0.1)
    return job


def test_missing_models_message():
    j = wait(P.MANAGER.submit("image", {"prompt": "un chat", "enhance": False}))
    assert j["status"] == "erreur" and "Modèles manquants" in j["error"], j


def test_image_and_video_and_film():
    install_models()
    assert M.status()["features"]["video"]["ready"] and M.tier() == "standard"
    j = wait(P.MANAGER.submit("image", {"prompt": "un renard roux", "count": 2, "aspect": "16:9"}))
    assert j["status"] == "termine" and len(j["files"]) == 2, j
    assert (config.MEDIA_DIR / j["files"][0]["name"]).read_bytes()[:4] == b"\x89PNG"
    assert j["params"]["final_prompt"].startswith("A cinematic")
    assert any(c[0] == "/api/generate" and c[1]["keep_alive"] == 0 for c in ollama.calls)   # VRAM libérée
    wf = comfy.prompts[-1]
    assert [v for v in wf.values() if v["class_type"] == "EmptySD3LatentImage"][0]["inputs"]["width"] % 16 == 0

    j = wait(P.MANAGER.submit("video", {"prompt": "renard qui court", "seconds": 5, "image_first": True}))
    assert j["status"] == "termine" and j["files"][0]["kind"] == "video", j
    assert montage.duration(config.MEDIA_DIR / j["files"][0]["name"]) > 1
    classes = [v["class_type"] for v in comfy.prompts[-1].values()]
    assert "Wan22ImageToVideoLatent" in classes and "LoadImage" in classes

    # retouche et agrandissement à partir d'une image du dossier média
    name = j["files"][0]["name"].replace(".mp4", "")
    (config.MEDIA_DIR / "uploads" / "a.png").write_bytes(FS.PNG)
    j = wait(P.MANAGER.submit("edit", {"prompt": "de nuit", "image": "uploads/a.png", "enhance": False}))
    assert j["status"] == "termine", j
    j = wait(P.MANAGER.submit("upscale", {"image": "uploads/a.png"}))
    assert j["status"] == "termine", j
    j = wait(P.MANAGER.submit("edit", {"prompt": "x", "image": "../../etc/passwd", "enhance": False}))
    assert j["status"] == "erreur" and "introuvable" in j["error"]

    plan = storyboard.plan("un renard dans la neige", 2)
    assert len(plan["scenes"]) == 2 and plan["scenes"][0]["narration"]
    j = wait(P.MANAGER.submit("film", {"title": "Renard", "scenes": plan["scenes"], "voice": "femme", "subtitles": True, "seconds": 3}), 120)
    assert j["status"] == "termine", j
    out = config.MEDIA_DIR / j["files"][0]["name"]
    assert out.is_file() and montage.duration(out) >= 3.4, montage.duration(out)


def test_comfy_error_explained():
    c = FS.Comfy(TMP, fail_on="UNETLoader")
    try:
        ComfyClient(c.url).queue({"1": {"class_type": "UNETLoader", "inputs": {}}})
        assert False
    except ComfyError as e:
        assert "UNETLoader" in str(e) and "Value not in list" in str(e)
    c.stop()


def test_storyboard_fallback():
    old = config.OLLAMA_URL
    config.OLLAMA_URL = "http://127.0.0.1:9"
    try:
        p = storyboard.plan("une ville futuriste", 3)
        assert len(p["scenes"]) == 3 and "futuriste" in p["scenes"][0]["prompt"]
        assert enhance.enhance("image", "chat") == "chat"
    finally:
        config.OLLAMA_URL = old


def test_cancel_and_restart():
    release = []
    mgr = P.JobManager({"slow": lambda job, ctl: [time.sleep(0.05) or None for _ in range(100) if not ctl.cancelled()]})
    a = mgr.submit("slow", {"prompt": "a"})
    b = mgr.submit("slow", {"prompt": "b"})
    time.sleep(0.3)
    assert mgr.cancel(b["id"]) and b["status"] == "annule"
    assert mgr.cancel(a["id"])
    wait(a)
    assert a["status"] == "annule"
    stuck = dict(a, id="zzzz", status="en_cours")
    mgr._save(stuck)
    assert P.JobManager({}).jobs["zzzz"]["status"] == "erreur"


def test_voice_clone():
    import sys as _s
    from ryme import voice_clone, tts
    refs = TMP / "refs"
    refs.mkdir()
    (refs / "narrateur.wav").write_bytes(b"RIFF")
    voice_clone.REF_DIR = refs
    voice_clone.WORKER = Path(__file__).parent / "fake_voice_worker.py"
    os.environ["RYME_VOICE_PYTHON"] = _s.executable
    assert voice_clone.available() and voice_clone.list_voices() == ["narrateur"]
    d = tts.synthesize("Nadia et Aicha sont deux épouses rivales.", TMP / "c.wav", "clone:narrateur")
    assert d > 0.5
    try:
        tts.synthesize("x", TMP / "d.wav", "clone:inconnu")
        assert False
    except tts.TtsError as e:
        assert "introuvable" in str(e)
    assert S_clean({"voice": "clone:narrateur", "scenes": [{"prompt": "a"}]})["voice"] == "clone:narrateur"
    assert S_clean({"voice": "clone:../../x", "scenes": [{"prompt": "a"}]})["voice"] == "femme"
    # film avec voix clonée : la narration est mixée
    install_models()
    j = wait(P.MANAGER.submit("film", {"title": "Voix", "scenes": [{"prompt": "a fox", "narration": "Un renard traverse la neige."}],
                                       "voice": "clone:narrateur", "subtitles": True, "seconds": 3}), 120)
    assert j["status"] == "termine", j
    assert montage.duration(config.MEDIA_DIR / j["files"][0]["name"]) >= 2.0


def S_clean(p):
    from ryme.media import service
    return service.clean_params("film", p)



def test_compact_edition():
    """Édition Compact : seulement Flux.2 Klein distillé installé -> images IA + vidéos en images animées."""
    import shutil
    shutil.rmtree(config.COMFY_DIR / "models")
    for f in ("klein_dist_unet", "qwen_fp8", "klein_vae", "esrgan"):
        p = M.path_of(f)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"\0" * 1_100_000)
    st = M.status()
    assert st["video_mode"] == "images" and st["ready"] == {"image": True, "edit": True, "upscale": True, "video": True}, st
    assert M.klein_distilled()
    n0 = len(comfy.prompts)
    j = wait(P.MANAGER.submit("image", {"prompt": "un renard", "enhance": False}))
    assert j["status"] == "termine", j
    wf = comfy.prompts[-1]
    assert wf["1"]["inputs"]["unet_name"] == "flux-2-klein-4b-fp8.safetensors" and wf["2"]["inputs"]["clip_name"] == "qwen_3_4b_fp8_mixed.safetensors"
    assert wf["7"]["inputs"]["steps"] == 4 and wf["9"]["inputs"]["cfg"] == 1
    j = wait(P.MANAGER.submit("video", {"prompt": "un renard court", "seconds": 3, "enhance": False}))
    assert j["status"] == "termine" and j["files"][0]["kind"] == "video", j
    assert abs(montage.duration(config.MEDIA_DIR / j["files"][0]["name"]) - 3) < 0.3
    assert "SaveVideo" not in {v["class_type"] for w in comfy.prompts[n0:] for v in w.values()}   # aucune vidéo IA demandée
    (config.MEDIA_DIR / "uploads" / "b.png").write_bytes(FS.PNG)
    j = wait(P.MANAGER.submit("edit", {"prompt": "de nuit", "image": "uploads/b.png", "enhance": False}))
    assert j["status"] == "termine", j
    assert comfy.prompts[-1]["15"]["inputs"]["cfg"] == 1 and comfy.prompts[-1]["13"]["inputs"]["steps"] == 4
    j = wait(P.MANAGER.submit("film", {"title": "Compact", "scenes": [{"prompt": "a fox", "narration": "Un renard."}, {"prompt": "fox 2", "narration": "Il court."}],
                                       "voice": "clone:narrateur", "subtitles": True, "seconds": 3}), 120)
    assert j["status"] == "termine", j
    assert montage.duration(config.MEDIA_DIR / j["files"][0]["name"]) >= 5
    shutil.rmtree(config.COMFY_DIR / "models")
    j = wait(P.MANAGER.submit("video", {"prompt": "x", "enhance": False}))
    assert j["status"] == "erreur" and "manquants" in j["error"], j


def test_cpu_edition():
    """Édition Processeur : Stable Diffusion 1.5 + LCM, pas de carte graphique, films en images animées."""
    import shutil
    shutil.rmtree(config.COMFY_DIR / "models", ignore_errors=True)
    for f in ("sd15", "lcm_lora", "esrgan"):
        p = M.path_of(f)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"\0" * 1_100_000)
    config.CPU_MODE = True
    try:
        st = M.status()
        assert st["engine"] == "sd15" and st["cpu"] and st["video_mode"] == "images" and st["ready"]["image"] and st["ready"]["edit"], st
        j = wait(P.MANAGER.submit("image", {"prompt": "un renard", "aspect": "16:9", "enhance": False}))
        assert j["status"] == "termine", j
        wf = comfy.prompts[-1]
        assert wf["1"]["class_type"] == "CheckpointLoaderSimple" and wf["3"]["inputs"]["sampling"] == "lcm" and wf["7"]["inputs"]["sampler_name"] == "lcm"
        assert wf["6"]["inputs"]["width"] <= 640 and wf["6"]["inputs"]["width"] % 8 == 0 and wf["6"]["inputs"]["height"] % 8 == 0
        (config.MEDIA_DIR / "uploads" / "c.png").write_bytes(FS.PNG)
        j = wait(P.MANAGER.submit("edit", {"prompt": "de nuit", "image": "uploads/c.png", "enhance": False}))
        assert j["status"] == "termine", j
        assert comfy.prompts[-1]["9"]["inputs"]["denoise"] < 1
        n0 = len(comfy.prompts)
        j = wait(P.MANAGER.submit("film", {"title": "CPU", "scenes": [{"prompt": "a fox", "narration": ""}, {"prompt": "fox 2", "narration": ""}],
                                           "voice": "aucune", "subtitles": False, "seconds": 3}), 120)
        assert j["status"] == "termine", j
        assert montage.duration(config.MEDIA_DIR / j["files"][0]["name"]) >= 5
        assert all("SaveVideo" not in {v["class_type"] for v in w.values()} for w in comfy.prompts[n0:])
        assert max(v["inputs"]["width"] for w in comfy.prompts[n0:] for v in w.values() if v["class_type"] == "EmptyLatentImage") <= 704
    finally:
        config.CPU_MODE = False


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v()
            print("ok", k)
