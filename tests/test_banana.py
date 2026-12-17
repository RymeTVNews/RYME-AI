"""Tests de RYME AI (interface Banana) : routes, histoires, audio, PDF, planificateur — moteur GPU simulé."""
import asyncio
import os
import sys
import tempfile
from pathlib import Path

TMP = Path(tempfile.mkdtemp())
os.environ.update(RYME_DATA_DIR=str(TMP / "data"))
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import stubs  # noqa: E402
stubs.install()
import numpy as np  # noqa: E402
from ryme_ai import config, app as A  # noqa: E402
from ryme_ai.engines import video as V, image as I  # noqa: E402


def fake_frames(prompt, negative_prompt="", frames=None, steps=None, height=None, width=None, fps=None, progress_cb=None, seed=42):
    n = frames or 8
    rng = np.random.default_rng(seed)
    f = rng.integers(0, 255, (n, 64, 96, 3), dtype=np.uint8)
    if progress_cb:
        progress_cb(1.0)
    return f, 8


_real_generate_frames = V.generate_frames
V.generate_frames = fake_frames
run = lambda c: asyncio.run(c)


def test_status():
    s = run(A.status())
    assert s["name"] == "RYME AI" and "video" in s and "tts" in s and s["transitions"]
    assert run(A.styles())["styles"] and run(A.presets())["presets"]


def test_video_route():
    r = run(A.generate_video(A.GenerateVideoRequest(prompt="un chat sur la lune", style=None)))
    p = config.OUTPUT_DIR / r["file"]
    assert p.exists() and p.stat().st_size > 1000


def test_story_with_audio_and_pdf():
    r = run(A.generate_story_endpoint(A.StoryRequest(topic="un robot qui apprend à peindre", n_scenes=2, music=True, sfx=True, pdf=True, transition="crossfade")))
    assert (config.OUTPUT_DIR / r["file"]).stat().st_size > 5000, r
    assert r["pdf_url"] and (config.OUTPUT_DIR / Path(r["pdf_url"]).name).exists()
    assert r["audio"] and r["audio"].get("mixed"), r["audio"]
    assert len(r["scenes"]) == 2
    outs = run(A.list_outputs())["outputs"]
    assert any(o["type"] == "mp4" for o in outs)


def test_transitions_all():
    from ryme_ai.transitions import TRANSITIONS
    from ryme_ai import stories
    names = [t["id"] if isinstance(t, dict) else t for t in TRANSITIONS]
    for t in names:
        r = stories.generate_story("test", n_scenes=2, transition=t)
        assert len(r["mp4"]) > 1000, t


def test_schedule_and_publishers():
    pub = run(A.create_publisher(A.PublisherCreate(type=A.PUBLISHER_TYPES[0], name="x", config={})))
    assert run(A.get_publishers())["publishers"]
    s = run(A.create_schedule(A.ScheduleRequest(video_file="a.mp4", title="t", scheduled_at="2099-01-01T10:00:00")))
    assert run(A.get_schedules())["schedules"]
    run(A.delete_schedule(A.ScheduleDelete(id=s["id"])))
    run(A.delete_publisher(A.PublisherDelete(id=pub["id"])))


def test_real_engine_conversion_with_fake_pipe():
    """Moteur AnimateDiff réel (conversion PIL -> numpy, rappel de progression, MP4) avec un faux pipeline et un faux torch."""
    import importlib.machinery
    import types
    from PIL import Image

    torch = types.ModuleType("torch")
    torch.__spec__ = importlib.machinery.ModuleSpec("torch", None)
    torch.float16 = "f16"; torch.float32 = "f32"
    torch.cuda = types.SimpleNamespace(is_available=lambda: True, device_count=lambda: 1,
                                       get_device_name=lambda i: "NVIDIA GeForce RTX 3080 Ti",
                                       get_device_properties=lambda i: types.SimpleNamespace(total_memory=12 * 1024 ** 3))
    torch.backends = types.SimpleNamespace(mps=types.SimpleNamespace(is_available=lambda: False))
    torch.Generator = lambda device="cpu": types.SimpleNamespace(manual_seed=lambda s: None)
    old = sys.modules.get("torch")
    sys.modules["torch"] = torch
    seen = []

    class Pipe:
        def __call__(self, prompt=None, negative_prompt=None, num_frames=8, num_inference_steps=4, height=64, width=64,
                     generator=None, output_type="latent", callback_on_step_end=None):
            assert output_type == "pil"
            for i in range(num_inference_steps):
                callback_on_step_end(self, i, 0, {})
            return types.SimpleNamespace(frames=[[Image.new("RGB", (width, height), (i * 10, 50, 90)) for i in range(num_frames)]])

    try:
        V._pipe = Pipe()
        frames, fps = _real_generate_frames("chat", frames=6, steps=4, height=64, width=96, fps=8, progress_cb=seen.append)
        assert frames.shape == (6, 64, 96, 3) and frames.dtype == np.uint8 and fps == 8, frames.shape
        assert seen and abs(seen[-1] - 1.0) < 1e-6
        mp4 = V.encode_mp4(frames, fps)
        assert mp4[4:8] == b"ftyp"
        assert "3080" in V._detect_device()[1]
    finally:
        V._pipe = None
        if old is None:
            sys.modules.pop("torch", None)
        else:
            sys.modules["torch"] = old


def test_hardware_profile_3080ti():
    from ryme_ai import hardware
    orig, orig_ram = hardware.gpu, hardware.ram_gb
    hardware.gpu = lambda: ("NVIDIA GeForce RTX 3080 Ti", 12.0)
    hardware.ram_gb = lambda: 16.0
    try:
        p = hardware.profile()
        assert p["tier"] == "gpu12" and p["offload"] is False and p["max_frames"] == 24
        f, h, w = hardware.clamp_video(16, 512, 768)
        assert (f, h, w) == (16, 512, 768)   # le réglage par défaut passe tel quel
        f, h, w = hardware.clamp_video(100, 2048, 2048)
        assert f == 24 and h * w <= 512 * 768 and h % 8 == 0 and w % 8 == 0
        hardware.gpu = lambda: ("GTX 1060", 6.0)
        assert hardware.profile()["offload"] is True
    finally:
        hardware.gpu, hardware.ram_gb = orig, orig_ram


def test_oom_retry_switches_to_offload():
    import importlib.machinery
    import types
    from PIL import Image
    from ryme_ai import hardware
    torch = types.ModuleType("torch")
    torch.__spec__ = importlib.machinery.ModuleSpec("torch", None)
    torch.float16 = "f16"; torch.float32 = "f32"
    torch.cuda = types.SimpleNamespace(is_available=lambda: True, device_count=lambda: 1, empty_cache=lambda: None,
                                       get_device_name=lambda i: "RTX 3080 Ti",
                                       get_device_properties=lambda i: types.SimpleNamespace(total_memory=12 * 1024 ** 3))
    torch.backends = types.SimpleNamespace(mps=types.SimpleNamespace(is_available=lambda: False))
    torch.Generator = lambda device="cpu": types.SimpleNamespace(manual_seed=lambda s: None)
    old = sys.modules.get("torch")
    sys.modules["torch"] = torch
    state = {"calls": 0, "offload": False}

    class Pipe:
        def __call__(self, prompt=None, negative_prompt=None, num_frames=8, num_inference_steps=4, height=64, width=64,
                     generator=None, output_type="latent"):
            state["calls"] += 1
            if state["calls"] == 1:
                raise RuntimeError("CUDA out of memory. Tried to allocate 2.00 GiB")
            return types.SimpleNamespace(frames=[[Image.new("RGB", (width, height)) for _ in range(num_frames)]])
        def enable_model_cpu_offload(self):
            state["offload"] = True

    try:
        V._pipe = Pipe()
        frames, fps = _real_generate_frames("x", frames=4, steps=2, height=64, width=64, fps=8)
        assert state == {"calls": 2, "offload": True} and frames.shape[0] == 4
    finally:
        V._pipe = None
        if old is None:
            sys.modules.pop("torch", None)
        else:
            sys.modules["torch"] = old


def test_errors_clear():
    try:
        run(A.generate_video(A.GenerateVideoRequest(prompt="  ")))
        assert False
    except A.HTTPException as e:
        assert e.status_code == 400


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("ok", n)
