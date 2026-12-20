"""Test de bout en bout de l'Atelier avec un faux moteur (sans carte graphique) et un faux Ollama (vrai ffmpeg)."""
import os
import sys
import tempfile
import time
from pathlib import Path

TMP = Path(tempfile.mkdtemp())
os.environ.update(RYME_WORKSPACE=str(TMP / "ws"), RYME_MODEL_DIR=str(TMP / "models"), RYME_ENCODER="cpu")
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
import fake_servers as FS  # noqa: E402
from ryme import config  # noqa: E402
from ryme.media import engine as E, models as M, pipeline as P, service as S, storyboard, enhance, montage  # noqa: E402

ollama = FS.Ollama(lambda b: '{"title":"Renard","scenes":[{"prompt":"a red fox in snow, slow pan","narration":"Un renard traverse la neige."},{"prompt":"fox close-up","narration":"Il s\'arrête et regarde."}]}'
                   if "storyboard" in b["messages"][0]["content"] else "A cinematic photo of a fox")
config.OLLAMA_URL = ollama.url

MP4 = TMP / "fake.mp4"
FS.make_mp4(MP4)
CALLS = []


class FakeEngine:
    """Remplace PyTorch : renvoie de vraies images / vidéos de test et note ce qu'on lui demande."""
    def alive(self):
        return True

    def image(self, prompt, w, h, seed=None, negative="", steps=None, progress=None, cancelled=None, quality="standard"):
        CALLS.append(("image", prompt, w, h, seed, negative))
        progress and progress("image", 1.0)
        return FS.PNG

    def edit(self, prompt, png, seed=None, strength=0.6, progress=None, cancelled=None):
        CALLS.append(("edit", prompt, strength))
        return FS.PNG

    def upscale(self, png, factor=2):
        CALLS.append(("upscale", factor))
        return FS.PNG

    def video_upscale(self, src, progress=None, cancelled=None, **k):
        CALLS.append(("video_upscale", Path(src).name))
        return MP4.read_bytes()

    def video(self, prompt, aspect="16:9", seconds=3, seed=None, progress=None, cancelled=None):
        CALLS.append(("video", prompt, aspect, seconds))
        progress and progress("video", 1.0)
        return MP4.read_bytes()


P.client = FakeEngine()
HAVE = {"libs": True, "cached": set()}
REAL_CACHED = E.cached
E.has_libs = lambda: HAVE["libs"]
E.cached = lambda repo: repo in HAVE["cached"]


def wait(job, t=60):
    t0 = time.time()
    while job["status"] in ("en_attente", "en_cours"):
        assert time.time() - t0 < t, job
        time.sleep(0.1)
    return job


def test_missing_models_message():
    j = wait(P.MANAGER.submit("image", {"prompt": "un chat", "enhance": False}))
    assert j["status"] == "erreur" and "pas encore téléchargé" in j["error"], j
    HAVE["libs"] = False
    assert M.missing("image") == ["PyTorch + diffusers"] and not M.status()["ready"]["image"]
    HAVE["libs"] = True


def test_image_and_video_and_film():
    HAVE["cached"] = {E.IMAGE_MODEL}
    st = M.status()
    assert st["ready"]["image"] and st["video_mode"] == "images", st
    j = wait(P.MANAGER.submit("image", S.clean_params("image", {"prompt": "un renard roux", "count": 2, "aspect": "16:9", "style": "cinema", "negative": "flou"})))
    assert j["status"] == "termine" and len(j["files"]) == 2, j
    assert (config.MEDIA_DIR / j["files"][0]["name"]).read_bytes()[:4] == b"\x89PNG"
    assert j["params"]["final_prompt"].startswith("A cinematic")
    assert any(c[0] == "/api/generate" and c[1]["keep_alive"] == 0 for c in ollama.calls)   # VRAM libérée
    im = [c for c in CALLS if c[0] == "image"][-1]
    assert im[2] % 8 == 0 and im[3] % 8 == 0 and im[2] > im[3] and im[5] == "flou", im
    assert "cinematic" in im[1].lower()

    # vidéo : sans AnimateDiff -> image animée (zoom), durée respectée
    j = wait(P.MANAGER.submit("video", S.clean_params("video", {"prompt": "renard qui court", "seconds": 4})))
    assert j["status"] == "termine" and j["files"][0]["kind"] == "video", j
    assert abs(montage.duration(config.MEDIA_DIR / j["files"][0]["name"]) - 4) < 0.4
    # vidéo IA : AnimateDiff (3 s max) puis Wan 2.1 (5 s max)
    HAVE["cached"] |= {E.VIDEO_BASE, E.VIDEO_MOTION}
    assert M.status()["video_mode"] == "ia"
    j = wait(P.MANAGER.submit("video", S.clean_params("video", {"prompt": "renard qui court", "seconds": 8})))
    assert j["status"] == "termine" and [c for c in CALLS if c[0] == "video"][-1][3] <= 3, j
    HAVE["cached"] |= {E.VIDEO_WAN, E.IMAGE_HQ}
    st = M.status()
    assert st["video_mode"] == "wan" and st["hq_images"] and st["video_engine"] == "Wan 2.1", st
    j = wait(P.MANAGER.submit("video", S.clean_params("video", {"prompt": "renard qui court", "seconds": 8, "grade": True})))
    assert j["status"] == "termine" and 4 < [c for c in CALLS if c[0] == "video"][-1][3] <= 5, j
    assert montage.duration(config.MEDIA_DIR / j["files"][0]["name"]) > 1   # finition cinéma : le fichier reste lisible
    # qualité maximale + agrandissement IA
    j = wait(P.MANAGER.submit("image", S.clean_params("image", {"prompt": "un phare", "quality": "haute", "hd": True, "enhance": False})))
    assert j["status"] == "termine" and CALLS[-1] == ("upscale", 2), j
    # amélioration d'une vidéo de la bibliothèque
    vid = [f for f in config.MEDIA_DIR.iterdir() if f.suffix == ".mp4"][0]
    j = wait(P.MANAGER.submit("video_enhance", S.clean_params("video_enhance", {"video": vid.name, "grade": True})))
    assert j["status"] == "termine" and ("video_upscale", vid.name) in CALLS and j["files"][0]["name"].startswith(("2",)), j

    (config.MEDIA_DIR / "uploads").mkdir(exist_ok=True)
    (config.MEDIA_DIR / "uploads" / "a.png").write_bytes(FS.PNG)
    j = wait(P.MANAGER.submit("edit", S.clean_params("edit", {"prompt": "de nuit", "image": "uploads/a.png", "enhance": False, "strength": 0.4})))
    assert j["status"] == "termine" and CALLS[-1] == ("edit", "de nuit", 0.4), j
    j = wait(P.MANAGER.submit("upscale", S.clean_params("upscale", {"image": "uploads/a.png"})))
    assert j["status"] == "termine", j
    try:
        S.clean_params("edit", {"prompt": "x", "image": "../../etc/passwd"})
        assert False
    except ValueError as e:
        assert "introuvable" in str(e)

    plan = storyboard.plan("un renard dans la neige", 2)
    assert len(plan["scenes"]) == 2 and plan["scenes"][0]["narration"]
    for trans in ("fade", "circleopen"):
        p = S.clean_params("film", {"title": "Renard", "scenes": plan["scenes"], "voice": "femme", "subtitles": True, "seconds": 3,
                                    "transition": trans, "music": "mood:epic", "style": "anime"})
        assert p["transition"] == trans and p["music"] == "mood:epic"
        j = wait(P.MANAGER.submit("film", p), 180)
        assert j["status"] == "termine", j
        out = config.MEDIA_DIR / j["files"][0]["name"]
        assert out.is_file() and montage.duration(out) >= 3.4, montage.duration(out)
    # film avec clips IA
    p = S.clean_params("film", {"title": "IA", "scenes": [{"prompt": "a", "narration": ""}, {"prompt": "b", "narration": ""}], "voice": "aucune", "motion": "ia", "subtitles": False})
    j = wait(P.MANAGER.submit("film", p), 180)
    assert j["status"] == "termine" and len([c for c in CALLS if c[0] == "video"]) >= 3, j


def test_finish_and_pick():
    out = TMP / "g.mp4"
    out.write_bytes(MP4.read_bytes())
    assert montage.finish(out, True) and montage.duration(out) > 1 and not montage.finish(out, False)
    HAVE["cached"] = set()
    assert E.pick_image_model("rapide") == E.IMAGE_MODEL and E.pick_image_model("haute") == E.IMAGE_HQ
    HAVE["cached"] = {E.IMAGE_MODEL}
    assert E.pick_image_model("haute") == E.IMAGE_MODEL   # SDXL absent : on se rabat sur Turbo
    HAVE["cached"] = {E.IMAGE_HQ}
    assert E.pick_image_model("rapide") == E.IMAGE_HQ and E.long_side("haute") == 1024


def test_params_are_cleaned():
    assert S.clean_params("film", {"scenes": [{"prompt": "a"}], "transition": "rm -rf", "music": "mood:../x", "style": "nimporte"})["transition"] == "fade"
    p = S.clean_params("film", {"scenes": [{"prompt": "a"}], "music": "mood:../x", "style": "nimporte"})
    assert "music" not in p and p["style"] is None
    cat = S.catalog()
    assert len(cat["styles"]) >= 10 and cat["presets"] and "fade" in cat["transitions"] and "16:9" in cat["aspects"]
    assert S.clean_params("image", {"prompt": "x", "aspect": "7:3"})["aspect"] == "1:1"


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
    assert S.clean_params("film", {"voice": "clone:narrateur", "scenes": [{"prompt": "a"}]})["voice"] == "clone:narrateur"
    assert S.clean_params("film", {"voice": "clone:../../x", "scenes": [{"prompt": "a"}]})["voice"] == "femme"
    j = wait(P.MANAGER.submit("film", S.clean_params("film", {"title": "Voix", "scenes": [{"prompt": "a fox", "narration": "Un renard traverse la neige."}],
                                                               "voice": "clone:narrateur", "subtitles": True, "seconds": 3})), 120)
    assert j["status"] == "termine", j
    assert montage.duration(config.MEDIA_DIR / j["files"][0]["name"]) >= 2.0


def test_real_cache_check():
    """Le vrai contrôle du cache des modèles (non truqué) fonctionne : régression config.MODEL_DIR manquant."""
    assert config.MODEL_DIR and REAL_CACHED("stabilityai/sdxl-turbo") is False
    snap = config.MODEL_DIR / "hub" / "models--stabilityai--sdxl-turbo" / "snapshots" / "abc"
    snap.mkdir(parents=True)
    assert REAL_CACHED("stabilityai/sdxl-turbo") is True
    assert S.diagnostic_report()["checks"] and S.test_engine()["ok"] in (True, False)


def test_diagnostic_text():
    from ryme.media import diagnostic as D
    HAVE["libs"] = False
    r = D.report()
    assert r["checks"] and all({"name", "ok", "detail"} <= set(c) for c in r["checks"])


def test_real_video_upscale_fallback():
    """Vrai code de video_upscale (ffmpeg réel) sans Real-ESRGAN : agrandissement simple, 30 images/s, son conservé."""
    import subprocess, shutil
    src = TMP / "av.mp4"
    subprocess.run([shutil.which("ffmpeg"), "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=duration=1:size=160x90:rate=12", "-f", "lavfi", "-i", "sine=duration=1",
                    "-pix_fmt", "yuv420p", "-shortest", str(src)], check=True)
    eng = E.Engine()
    eng._esrgan = lambda: None
    got = []
    data = eng.video_upscale(src, progress=lambda l, f: got.append(f))
    out = TMP / "up.mp4"
    out.write_bytes(data)
    assert got and got[-1] == 1.0
    info = subprocess.run([shutil.which("ffmpeg"), "-hide_banner", "-i", str(out)], capture_output=True, text=True).stderr
    assert "320x180" in info and "Audio:" in info and "30 fps" in info, info


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v()
            print("ok", k)
