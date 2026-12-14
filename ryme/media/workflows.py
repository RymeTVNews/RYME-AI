"""Graphes ComfyUI (format API) : chaque fonction renvoie (workflow, id_du_noeud_de_sortie).
Construits d'après les modèles officiels de ComfyUI (blueprints)."""
import random
from . import models as M

NEG_VIDEO = ("blurry, static, overexposed, low quality, jpeg artifacts, deformed, extra fingers, bad hands, bad face, "
             "disfigured, cluttered background, subtitles, watermark, text")
ASPECTS = {"16:9": (16, 9), "9:16": (9, 16), "1:1": (1, 1), "4:3": (4, 3), "3:4": (3, 4), "21:9": (21, 9)}


def seed_or_random(seed):
    return int(seed) if seed not in (None, "", -1) else random.randint(0, 2**32 - 1)


def snap(v, step=32, lo=256, hi=2048):
    return max(lo, min(hi, int(round(v / step)) * step))


def size_for(aspect: str, long_side: int, step: int = 32):
    a, b = ASPECTS.get(aspect, (16, 9))
    if a >= b:
        w, h = long_side, long_side * b / a
    else:
        h, w = long_side, long_side * a / b
    return snap(w, step), snap(h, step)


def frames_for(seconds: float, fps: int, step: int = 4, max_frames: int = 241) -> int:
    """Nombre d'images valide pour Wan (multiple de 4, plus 1)."""
    n = int(round(seconds * fps / step)) * step + 1
    return max(step + 1, min(max_frames, n))


def txt2img(prompt, width=1024, height=1024, seed=None, steps=8, prefix="RYME_img"):
    w = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": M.name_of("z_unet"), "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": M.name_of("qwen"), "type": "lumina2"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": M.name_of("z_vae")}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "5": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["4", 0]}},
        "6": {"class_type": "EmptySD3LatentImage", "inputs": {"width": snap(width, 16, 256, 2560), "height": snap(height, 16, 256, 2560), "batch_size": 1}},
        "7": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["1", 0], "shift": 3}},
        "8": {"class_type": "KSampler", "inputs": {"model": ["7", 0], "positive": ["4", 0], "negative": ["5", 0],
              "latent_image": ["6", 0], "seed": seed_or_random(seed), "steps": int(steps), "cfg": 1,
              "sampler_name": "res_multistep", "scheduler": "simple", "denoise": 1}},
        "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
        "10": {"class_type": "SaveImage", "inputs": {"images": ["9", 0], "filename_prefix": prefix}},
    }
    return w, "10"


def txt2img_klein(prompt, width=1024, height=1024, seed=None, steps=4, prefix="RYME_img"):
    """Texte -> image avec Flux.2 Klein 4B distillé (édition Compact : 4 étapes, tient dans 10 Go de disque)."""
    w, h = snap(width, 16, 256, 2048), snap(height, 16, 256, 2048)
    wf = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": M.name_of("klein_dist_unet"), "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": M.name_of("qwen_fp8"), "type": "flux2"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": M.name_of("klein_vae")}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "5": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["4", 0]}},
        "6": {"class_type": "EmptyFlux2LatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
        "7": {"class_type": "Flux2Scheduler", "inputs": {"steps": int(steps), "width": w, "height": h}},
        "8": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
        "9": {"class_type": "CFGGuider", "inputs": {"model": ["1", 0], "positive": ["4", 0], "negative": ["5", 0], "cfg": 1}},
        "10": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed_or_random(seed)}},
        "11": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["10", 0], "guider": ["9", 0], "sampler": ["8", 0],
               "sigmas": ["7", 0], "latent_image": ["6", 0]}},
        "12": {"class_type": "VAEDecode", "inputs": {"samples": ["11", 0], "vae": ["3", 0]}},
        "13": {"class_type": "SaveImage", "inputs": {"images": ["12", 0], "filename_prefix": prefix}},
    }
    return wf, "13"


NEG_SD = "blurry, low quality, deformed, bad anatomy, extra fingers, watermark, text, signature"


def _sd15_base(prompt):
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": M.name_of("sd15")}},
        "2": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "lora_name": M.name_of("lcm_lora"), "strength_model": 1}},
        "3": {"class_type": "ModelSamplingDiscrete", "inputs": {"model": ["2", 0], "sampling": "lcm", "zsnr": False}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["1", 1]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": NEG_SD, "clip": ["1", 1]}},
    }


def txt2img_sd15(prompt, width=512, height=512, seed=None, steps=5, prefix="RYME_img"):
    """Texte -> image sur processeur : Stable Diffusion 1.5 + LCM-LoRA (4 à 6 étapes, ~2 Go)."""
    wf = _sd15_base(prompt)
    wf["6"] = {"class_type": "EmptyLatentImage", "inputs": {"width": snap(width, 8, 256, 1024), "height": snap(height, 8, 256, 1024), "batch_size": 1}}
    wf["7"] = {"class_type": "KSampler", "inputs": {"model": ["3", 0], "positive": ["4", 0], "negative": ["5", 0], "latent_image": ["6", 0],
               "seed": seed_or_random(seed), "steps": int(steps), "cfg": 1.5, "sampler_name": "lcm", "scheduler": "sgm_uniform", "denoise": 1}}
    wf["8"] = {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["1", 2]}}
    wf["9"] = {"class_type": "SaveImage", "inputs": {"images": ["8", 0], "filename_prefix": prefix}}
    return wf, "9"


def img2img_sd15(prompt, image_name, seed=None, denoise=0.55, steps=6, prefix="RYME_edit"):
    """Retouche sur processeur : l'image est refaite à partir de la photo d'origine selon la consigne (ressemblance partielle)."""
    wf = _sd15_base(prompt)
    wf["6"] = {"class_type": "LoadImage", "inputs": {"image": image_name}}
    wf["7"] = {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": ["6", 0], "upscale_method": "lanczos", "megapixels": 0.3, "resolution_steps": 8}}
    wf["8"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["7", 0], "vae": ["1", 2]}}
    wf["9"] = {"class_type": "KSampler", "inputs": {"model": ["3", 0], "positive": ["4", 0], "negative": ["5", 0], "latent_image": ["8", 0],
               "seed": seed_or_random(seed), "steps": int(steps), "cfg": 1.5, "sampler_name": "lcm", "scheduler": "sgm_uniform", "denoise": denoise}}
    wf["10"] = {"class_type": "VAEDecode", "inputs": {"samples": ["9", 0], "vae": ["1", 2]}}
    wf["11"] = {"class_type": "SaveImage", "inputs": {"images": ["10", 0], "filename_prefix": prefix}}
    return wf, "11"


def long_side(quality="standard", still=False):
    """Grand côté des images selon le moteur (Stable Diffusion 1.5 : 512 pixels naturels)."""
    if M.engine() == "sd15":
        return 640 if still else {"rapide": 384, "standard": 512, "haute": 640}.get(quality, 512)
    return 1280 if still else {"rapide": 768, "standard": 1024, "haute": 1536}.get(quality, 1024)


def image(prompt, width=1024, height=1024, seed=None, prefix="RYME_img"):
    """Texte -> image avec le moteur installé (Z-Image-Turbo, Flux.2 Klein distillé en Compact, ou SD 1.5 + LCM sur processeur)."""
    if M.engine() == "sd15":
        return txt2img_sd15(prompt, width, height, seed, prefix=prefix)
    if M.klein_distilled():
        return txt2img_klein(prompt, width, height, seed, prefix=prefix)
    return txt2img(prompt, width, height, seed, prefix=prefix)


def edit_image(prompt, image_name, seed=None, steps=None, prefix="RYME_edit", distilled=None):
    """Modifier une image existante d'après une consigne (Flux.2 Klein ; version distillée en 4 étapes dans l'édition Compact)."""
    if distilled is None and M.engine() == "sd15":
        return img2img_sd15(prompt, image_name, seed, prefix=prefix)
    distilled = M.klein_distilled() if distilled is None else distilled
    steps = steps or (4 if distilled else 20)
    w = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": M.name_of("klein_dist_unet" if distilled else "klein_unet"), "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": M.name_of("qwen_fp8" if distilled else "qwen"), "type": "flux2"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": M.name_of("klein_vae")}},
        "4": {"class_type": "LoadImage", "inputs": {"image": image_name}},
        "5": {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": ["4", 0], "upscale_method": "nearest-exact", "megapixels": 1, "resolution_steps": 1}},
        "6": {"class_type": "GetImageSize", "inputs": {"image": ["5", 0]}},
        "7": {"class_type": "VAEEncode", "inputs": {"pixels": ["5", 0], "vae": ["3", 0]}},
        "8": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "9": {"class_type": "CLIPTextEncode", "inputs": {"text": "", "clip": ["2", 0]}},
        "10": {"class_type": "ReferenceLatent", "inputs": {"conditioning": ["8", 0], "latent": ["7", 0]}},
        "11": {"class_type": "ReferenceLatent", "inputs": {"conditioning": ["9", 0], "latent": ["7", 0]}},
        "12": {"class_type": "EmptyFlux2LatentImage", "inputs": {"width": ["6", 0], "height": ["6", 1], "batch_size": 1}},
        "13": {"class_type": "Flux2Scheduler", "inputs": {"steps": int(steps), "width": ["6", 0], "height": ["6", 1]}},
        "14": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
        "15": {"class_type": "CFGGuider", "inputs": {"model": ["1", 0], "positive": ["10", 0], "negative": ["11", 0], "cfg": 1 if distilled else 5}},
        "16": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed_or_random(seed)}},
        "17": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["16", 0], "guider": ["15", 0], "sampler": ["14", 0],
               "sigmas": ["13", 0], "latent_image": ["12", 0]}},
        "18": {"class_type": "VAEDecode", "inputs": {"samples": ["17", 0], "vae": ["3", 0]}},
        "19": {"class_type": "SaveImage", "inputs": {"images": ["18", 0], "filename_prefix": prefix}},
    }
    return w, "19"


def upscale(image_name, prefix="RYME_x2"):
    """Agrandissement x2 (RealESRGAN x4 puis réduction de moitié : plus net qu'un simple zoom)."""
    w = {
        "1": {"class_type": "LoadImage", "inputs": {"image": image_name}},
        "2": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": M.name_of("esrgan")}},
        "3": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["2", 0], "image": ["1", 0]}},
        "4": {"class_type": "ImageScaleBy", "inputs": {"image": ["3", 0], "upscale_method": "lanczos", "scale_by": 0.5}},
        "5": {"class_type": "SaveImage", "inputs": {"images": ["4", 0], "filename_prefix": prefix}},
    }
    return w, "5"


def _tail(w, decode_id, fps, prefix, start=90):
    c, s = str(start), str(start + 1)
    w[c] = {"class_type": "CreateVideo", "inputs": {"images": [decode_id, 0], "fps": fps}}
    w[s] = {"class_type": "SaveVideo", "inputs": {"video": [c, 0], "filename_prefix": prefix, "format": "mp4"}}
    return s


def video_standard(prompt, width=1280, height=704, seconds=5, fps=24, seed=None, image_name=None, steps=20, prefix="RYME_vid"):
    """Wan 2.2 TI2V 5B : texte -> vidéo, ou image -> vidéo si image_name est donné."""
    width, height = snap(width, 32, 256, 1920), snap(height, 32, 256, 1920)
    lat = {"vae": ["3", 0], "width": width, "height": height, "length": frames_for(seconds, fps), "batch_size": 1}
    w = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": M.name_of("wan5_unet"), "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": M.name_of("umt5"), "type": "wan"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": M.name_of("wan5_vae")}},
        "4": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["1", 0], "shift": 8}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": NEG_VIDEO, "clip": ["2", 0]}},
        "8": {"class_type": "KSampler", "inputs": {"model": ["4", 0], "positive": ["5", 0], "negative": ["6", 0],
              "latent_image": ["7", 0], "seed": seed_or_random(seed), "steps": int(steps), "cfg": 5,
              "sampler_name": "uni_pc", "scheduler": "simple", "denoise": 1}},
        "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
    }
    if image_name:
        w["10"] = {"class_type": "LoadImage", "inputs": {"image": image_name}}
        w["11"] = {"class_type": "ImageScale", "inputs": {"image": ["10", 0], "upscale_method": "lanczos", "width": width, "height": height, "crop": "center"}}
        lat["start_image"] = ["11", 0]
    w["7"] = {"class_type": "Wan22ImageToVideoLatent", "inputs": lat}
    return w, _tail(w, "9", fps, prefix)


def video_pro(prompt, width=832, height=480, seconds=5, fps=16, seed=None, image_name=None, prefix="RYME_vidpro"):
    """Wan 2.2 14B (deux modèles bruit fort / bruit faible + LoRA 4 étapes)."""
    k = "i2v" if image_name else "t2v"
    width, height = snap(width, 16, 256, 1920), snap(height, 16, 256, 1920)
    sd = seed_or_random(seed)
    w = {
        "1": {"class_type": "CLIPLoader", "inputs": {"clip_name": M.name_of("umt5"), "type": "wan"}},
        "2": {"class_type": "VAELoader", "inputs": {"vae_name": M.name_of("wan21_vae")}},
        "3": {"class_type": "UNETLoader", "inputs": {"unet_name": M.name_of(f"wan14_{k}_high"), "weight_dtype": "default"}},
        "4": {"class_type": "UNETLoader", "inputs": {"unet_name": M.name_of(f"wan14_{k}_low"), "weight_dtype": "default"}},
        "5": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["3", 0], "lora_name": M.name_of(f"lora_{k}_high"), "strength_model": 1}},
        "6": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["4", 0], "lora_name": M.name_of(f"lora_{k}_low"), "strength_model": 1}},
        "7": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["5", 0], "shift": 5}},
        "8": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["6", 0], "shift": 5}},
        "9": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["1", 0]}},
        "10": {"class_type": "CLIPTextEncode", "inputs": {"text": NEG_VIDEO, "clip": ["1", 0]}},
    }
    length = frames_for(seconds, fps, max_frames=161)
    if image_name:
        w["11"] = {"class_type": "LoadImage", "inputs": {"image": image_name}}
        w["12"] = {"class_type": "WanImageToVideo", "inputs": {"positive": ["9", 0], "negative": ["10", 0], "vae": ["2", 0],
                   "width": width, "height": height, "length": length, "batch_size": 1, "start_image": ["11", 0]}}
        pos, neg, lat = ["12", 0], ["12", 1], ["12", 2]
    else:
        w["12"] = {"class_type": "EmptyHunyuanLatentVideo", "inputs": {"width": width, "height": height, "length": length, "batch_size": 1}}
        pos, neg, lat = ["9", 0], ["10", 0], ["12", 0]
    w["13"] = {"class_type": "KSamplerAdvanced", "inputs": {"model": ["7", 0], "add_noise": "enable", "noise_seed": sd, "steps": 4, "cfg": 1,
               "sampler_name": "euler", "scheduler": "simple", "positive": pos, "negative": neg, "latent_image": lat,
               "start_at_step": 0, "end_at_step": 2, "return_with_leftover_noise": "enable"}}
    w["14"] = {"class_type": "KSamplerAdvanced", "inputs": {"model": ["8", 0], "add_noise": "disable", "noise_seed": 0, "steps": 4, "cfg": 1,
               "sampler_name": "euler", "scheduler": "simple", "positive": pos, "negative": neg, "latent_image": ["13", 0],
               "start_at_step": 2, "end_at_step": 4, "return_with_leftover_noise": "disable"}}
    w["15"] = {"class_type": "VAEDecode", "inputs": {"samples": ["14", 0], "vae": ["2", 0]}}
    return w, _tail(w, "15", fps, prefix)


def video(prompt, aspect="16:9", seconds=5, seed=None, image_name=None, tier=None, prefix="RYME_vid"):
    """Choisit la qualité d'après la carte graphique."""
    tier = tier or M.tier()
    if tier == "pro":
        w, h = size_for(aspect, 832, 16)
        return video_pro(prompt, w, h, seconds, 16, seed, image_name, prefix)
    w, h = size_for(aspect, 1280, 32)
    return video_standard(prompt, w, h, seconds, 24, seed, image_name, prefix=prefix)


def feature_for_video(tier):
    return "video_pro" if tier == "pro" else "video"
