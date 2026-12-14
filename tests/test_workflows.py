"""Vérifie chaque workflow contre la liste des nœuds ComfyUI (extraite de son code source) : nœuds connus, entrées exactes, liens valides."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ryme.media import workflows as W, models as M  # noqa: E402

SCHEMA = json.loads((Path(__file__).parent / "comfy_schema.json").read_text(encoding="utf-8"))


def check(wf, out):
    assert out in wf and wf[out]["class_type"] in ("SaveImage", "SaveVideo")
    for nid, n in wf.items():
        ct = n["class_type"]
        assert ct in SCHEMA, f"nœud inconnu {ct}"
        req, opt = set(SCHEMA[ct]["required"]), set(SCHEMA[ct]["optional"])
        ins = set(n["inputs"])
        assert req <= ins, f"{ct} #{nid} : entrées manquantes {req - ins}"
        assert ins <= req | opt, f"{ct} #{nid} : entrées inconnues {ins - req - opt}"
        for k, v in n["inputs"].items():
            if isinstance(v, list):
                assert len(v) == 2 and v[0] in wf, f"{ct}.{k} : lien cassé {v}"


def all_workflows():
    yield W.txt2img("a cat")
    yield W.edit_image("make it night", "a.png")
    yield W.upscale("a.png")
    yield W.txt2img_klein("a cat", 1024, 576)
    yield W.edit_image("make it night", "a.png", distilled=True)
    yield W.txt2img_sd15("a cat", 512, 288)
    yield W.img2img_sd15("make it night", "a.png")
    for tier in ("standard", "pro"):
        for img in (None, "a.png"):
            yield W.video("a fox running", "16:9", 5, None, img, tier)
            yield W.video("a fox running", "9:16", 3, 7, img, tier)


def test_all():
    n = 0
    for wf, out in all_workflows():
        check(wf, out)
        json.dumps(wf)
        n += 1
    assert n == 15


def test_values():
    assert W.frames_for(5, 24) == 121 and (W.frames_for(3, 16) - 1) % 4 == 0
    w, h = W.size_for("9:16", 1280)
    assert (w, h) == (704, 1280) and w % 32 == 0 and h % 32 == 0
    wf, _ = W.video_standard("x", 1280, 704, 5, 24, 5, None)
    assert wf["7"]["inputs"]["length"] == 121 and wf["8"]["inputs"]["seed"] == 5


def test_catalog():
    ids = set(M.FILES)
    for feat, need in M.NEEDS.items():
        assert set(need) <= ids, feat
    for f in M.FILES.values():
        assert f["url"].startswith("https://huggingface.co/") and f["dest"].split("/")[0] in ("diffusion_models", "text_encoders", "vae", "loras", "upscale_models", "checkpoints")


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v()
            print("ok", k)
