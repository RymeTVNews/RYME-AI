"""Diagnostic de ComfyUI : explique en français pourquoi la création d'images ou de vidéos ne démarre pas."""
import time
from .. import config
from . import http, models as M

# (morceau du journal, explication pour l'utilisateur)
KNOWN = [
    ("found no nvidia driver", "Le pilote NVIDIA est absent ou trop ancien. Relancez INSTALLER_RYME_AI.bat (il installe le pilote) ou installez-le depuis nvidia.com/drivers, puis redémarrez le PC."),
    ("driver on your system is too old", "Le pilote NVIDIA est trop ancien pour cette version de ComfyUI. Relancez INSTALLER_RYME_AI.bat (installation du pilote) puis redémarrez le PC."),
    ("torch not compiled with cuda", "ComfyUI n'a pas trouvé de moteur CUDA. Relancez INSTALLER_RYME_AI.bat (il réinstalle ComfyUI pour votre pilote)."),
    ("dll load failed", "Un composant Windows manque (Visual C++). Relancez INSTALLER_RYME_AI.bat : il l'installe."),
    ("error 126", "Un composant Windows manque (Visual C++). Relancez INSTALLER_RYME_AI.bat : il l'installe."),
    ("vcruntime140", "Un composant Windows manque (Visual C++). Relancez INSTALLER_RYME_AI.bat : il l'installe."),
    ("only one usage of each socket address", "Le port 8188 est déjà utilisé : fermez les autres fenêtres ComfyUI (ou redémarrez le PC), puis relancez."),
    ("address already in use", "Le port 8188 est déjà utilisé : fermez les autres fenêtres ComfyUI (ou redémarrez le PC), puis relancez."),
    ("no module named", "Un composant Python de ComfyUI manque. Relancez INSTALLER_RYME_AI.bat pour réinstaller ComfyUI."),
    ("out of memory", "Mémoire de la carte graphique insuffisante. Fermez les autres programmes (jeux, navigateur) ou choisissez une qualité plus basse."),
    ("cuda error", "Erreur CUDA : mettez à jour le pilote NVIDIA (INSTALLER_RYME_AI.bat) puis redémarrez le PC."),
]


def log_tail(n=25) -> str:
    try:
        raw = config.COMFY_LOG.read_bytes()[-12000:]
    except OSError:
        return ""
    txt = raw.decode("utf-8", "replace")
    return "\n".join(txt.splitlines()[-n:])


def explain_log(tail: str = None) -> str:
    """Explication lisible d'après le journal de ComfyUI ('' si rien de reconnu)."""
    low = (log_tail(60) if tail is None else tail).lower()
    for key, msg in KNOWN:
        if key in low:
            return msg
    return ""


def down_message() -> str:
    """Message quand ComfyUI ne répond pas : cause probable + chemin du journal."""
    why = explain_log()
    if why:
        return "ComfyUI ne démarre pas. " + why
    if config.COMFY_LOG.exists():
        return ("ComfyUI ne répond pas (il démarre en 1 à 2 minutes la première fois). Patientez puis réessayez ; "
                "sinon lancez DIAGNOSTIC.bat. Journal : " + str(config.COMFY_LOG))
    return "ComfyUI ne répond pas. Fermez RYME AI puis relancez-le avec LANCER_RYME_AI.bat, ou lancez DIAGNOSTIC.bat."


def _combo_values(spec):
    """Liste des valeurs d'un champ de type liste dans /object_info (ancien et nouveau format)."""
    if not isinstance(spec, list) or not spec:
        return None
    if isinstance(spec[0], list):
        return spec[0]
    if spec[0] == "COMBO" and len(spec) > 1 and isinstance(spec[1], dict):
        return spec[1].get("options")
    return None


def check_workflow(workflow: dict, info: dict) -> list:
    """Problèmes d'un workflow par rapport à ce que ComfyUI sait faire : nœuds absents, fichiers de modèle non vus."""
    probs = []
    for nid, node in workflow.items():
        ct = node.get("class_type")
        if ct not in info:
            probs.append(f"ComfyUI est trop ancien ou incomplet : il ne connaît pas la fonction « {ct} ». Mettez-le à jour (INSTALLER_RYME_AI.bat).")
            continue
        req = {**(info[ct].get("input", {}).get("required") or {}), **(info[ct].get("input", {}).get("optional") or {})}
        for k, v in (node.get("inputs") or {}).items():
            if not isinstance(v, str):
                continue
            opts = _combo_values(req.get(k))
            if opts is not None and v not in opts:
                probs.append(f"{ct} : ComfyUI ne voit pas « {v} » (fichiers vus : {', '.join(map(str, opts[:4])) or 'aucun'}).")
    return probs


def report(client) -> dict:
    """État détaillé pour le bouton « Tester ComfyUI » et DIAGNOSTIC.bat."""
    checks = []

    def add(name, ok, detail=""):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    alive = client.alive()
    add("ComfyUI répond", alive, "" if alive else down_message())
    device = ""
    if alive:
        try:
            st = http.get_json(client.url + "/system_stats", timeout=10)
            d = (st.get("devices") or [{}])[0]
            device = d.get("name", "")
            vram = round((d.get("vram_total") or 0) / 1024 ** 3, 1)
            on_gpu = bool(device) and "cpu" not in device.lower()
            if config.CPU_MODE:
                add("Mode processeur", True, device)
            else:
                add("Carte graphique utilisée par ComfyUI", on_gpu,
                    f"{device} ({vram} Go)" if on_gpu else "ComfyUI tourne sur le processeur : le pilote NVIDIA/CUDA n'est pas utilisé. Relancez INSTALLER_RYME_AI.bat.")
            ver = st.get("system", {}).get("comfyui_version")
            if ver:
                add("Version de ComfyUI", True, str(ver))
        except Exception as e:
            add("Informations ComfyUI", False, str(e)[:200])
        try:
            info = http.get_json(client.url + "/object_info", timeout=60)
            from . import workflows as W
            feat = M.image_feature()
            if not M.missing(feat):
                wf, _ = W.image("test", 512, 512, seed=1)
                pr = check_workflow(wf, info)
                add("Fonction image prête", not pr, " ; ".join(pr))
            vm = M.video_mode()
            if vm != "images" and not M.missing("video" if vm == "standard" else "video_pro"):
                wf, _ = (W.video_standard if vm == "standard" else W.video_pro)("test", 480, 320, 1)
                pr = check_workflow(wf, info)
                add("Fonction vidéo prête", not pr, " ; ".join(pr))
        except Exception as e:
            add("Fonctions de ComfyUI", False, str(e)[:200])
    for feat, label in (("image", "Modèles d'image"), ("video", "Modèles vidéo")):
        miss = M.missing(feat if feat == "image" else ("video" if M.video_mode() != "pro" else "video_pro"))
        add(label, not miss, "" if not miss else "manquants : " + ", ".join(x.split("/")[-1] for x in miss[:4]) + " → relancez INSTALLER_RYME_AI.bat")
    add("FFmpeg (montage vidéo)", bool(config.ffmpeg_path()), "" if config.ffmpeg_path() else "introuvable : relancez INSTALLER_RYME_AI.bat")
    tail = log_tail(12)
    return {"ok": all(c["ok"] for c in checks), "checks": checks, "device": device, "log_tail": tail, "log_hint": explain_log(tail)}


def smoke(client, timeout=240) -> dict:
    """Crée une petite image de test (256 px) pour vérifier tout le trajet. Renvoie {ok, message, seconds}."""
    from . import workflows as W
    from .comfy_client import ComfyError
    t0 = time.time()
    if not client.alive():
        return {"ok": False, "message": down_message(), "seconds": 0}
    miss = M.missing(M.image_feature())
    if miss:
        return {"ok": False, "message": "Modèles manquants : " + ", ".join(x.split("/")[-1] for x in miss[:4]) + ". Relancez INSTALLER_RYME_AI.bat.", "seconds": 0}
    try:
        wf, out = W.image("a red apple on a table", 256, 256, seed=1, prefix="RYME_test")
        files = client.run(wf, out, timeout=timeout)
        return {"ok": bool(files), "message": "Test réussi : ComfyUI crée des images.", "seconds": round(time.time() - t0, 1)}
    except ComfyError as e:
        return {"ok": False, "message": (str(e) + " " + explain_log()).strip(), "seconds": round(time.time() - t0, 1)}
