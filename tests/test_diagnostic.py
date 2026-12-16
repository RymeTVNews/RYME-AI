"""Diagnostic ComfyUI : lecture du journal, vérification des workflows, rapport."""
import os
import sys
import tempfile
from pathlib import Path

TMP = Path(tempfile.mkdtemp())
os.environ.update(RYME_WORKSPACE=str(TMP / "ws"), RYME_COMFY_DIR=str(TMP / "ComfyUI"), RYME_COMFY_LOG=str(TMP / "logs" / "comfyui.log"))
sys.path[:0] = [str(Path(__file__).resolve().parent.parent)]
from ryme import config  # noqa: E402
from ryme.media import diagnostic as D, workflows as W  # noqa: E402


def test_log_hints():
    config.COMFY_LOG.parent.mkdir(parents=True)
    config.COMFY_LOG.write_text("RuntimeError: Found no NVIDIA driver on your system.\n", encoding="utf-8")
    assert "pilote" in D.explain_log().lower()
    assert "pilote" in D.down_message().lower()
    config.COMFY_LOG.write_text("OSError: [WinError 126] DLL load failed\n", encoding="utf-8")
    assert "Visual C++" in D.explain_log()
    config.COMFY_LOG.write_text("Starting server\n", encoding="utf-8")
    assert D.explain_log() == "" and "DIAGNOSTIC" in D.down_message()
    config.COMFY_LOG.unlink()
    assert "LANCER_RYME_AI" in D.down_message()


def test_check_workflow():
    wf, _ = W.txt2img("x", 512, 512, seed=1)
    info = {n["class_type"]: {"input": {"required": {}}} for n in wf.values()}
    assert D.check_workflow(wf, info) == []
    del info["KSampler"]
    assert any("KSampler" in p for p in D.check_workflow(wf, info))
    info["KSampler"] = {"input": {"required": {}}}
    info["UNETLoader"] = {"input": {"required": {"unet_name": [["autre.safetensors"]]}}}
    probs = D.check_workflow(wf, info)
    assert any("ne voit pas" in p for p in probs)
    name = [v["inputs"]["unet_name"] for v in wf.values() if v["class_type"] == "UNETLoader"][0]
    info["UNETLoader"]["input"]["required"]["unet_name"] = ["COMBO", {"options": [name]}]
    assert not any("ne voit pas" in p for p in D.check_workflow(wf, info))


if __name__ == "__main__":
    test_log_hints()
    test_check_workflow()
    print("ok")
