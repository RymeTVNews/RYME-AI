"""Publication automatique de vidéos sur les réseaux sociaux (100% local côté config).

Cadre de travail de « publishers » : chaque profil de publication est stocké
localement dans `data/publishers.json`. Aucune donnée n'est envoyée ailleurs
que vers la plateforme cible choisie par l'utilisateur.

Types de publishers :
  - local_drop : copie le fichier dans un dossier (toujours fonctionne, idéal pour tester /
    alimenter un outil externe type auto_upload).
  - webhook    : envoie la métadonnée (+ vidéo) vers une URL (CI, serveur, automatisation).
  - youtube    : téléversement YouTube Data API v3 (résumable). Requiert api_key + access_token.
  - twitter    : publication X (Twitter) API v2 (média + tweet). Requiert les tokens.
  - ftp        : téléversement FTP/SFTP.

Les vrais credentials sont fournis par l'utilisateur et stockés localement.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import time
import uuid
from pathlib import Path

import requests

from . import config

log = logging.getLogger("ryme.publishers")

CONFIG_FILE = config.DATA_DIR / "publishers.json"
PUBLISHER_TYPES = ["local_drop", "webhook", "youtube", "twitter", "ftp"]


# ------------------------------------------------------------------ config
def load_config() -> list[dict]:
    if not CONFIG_FILE.exists():
        return []
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            return data
    except Exception as exc:
        log.warning("Config publishers illisible (%s).", exc)
    return []


def save_config(publishers: list[dict]) -> None:
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(publishers, f, ensure_ascii=False, indent=2)


def list_publishers() -> list[dict]:
    return load_config()


def add_publisher(pub: dict) -> dict:
    pubs = load_config()
    pub.setdefault("id", f"pub_{uuid.uuid4().hex[:8]}")
    pubs = [p for p in pubs if p.get("id") != pub["id"]]
    pubs.append(pub)
    save_config(pubs)
    return pub


def remove_publisher(pub_id: str) -> bool:
    pubs = load_config()
    new = [p for p in pubs if p.get("id") != pub_id]
    if len(new) == len(pubs):
        return False
    save_config(new)
    return True


# ------------------------------------------------------------------ publishers
def _publish_local_drop(cfg: dict, video_path: str, title: str, description: str,
                        tags: list[str], thumbnail: str | None) -> dict:
    folder = cfg.get("folder", "")
    if not folder:
        return {"ok": False, "error": "dossier 'folder' non défini"}
    os.makedirs(folder, exist_ok=True)
    dest = os.path.join(folder, os.path.basename(video_path))
    shutil.copyfile(video_path, dest)
    return {"ok": True, "type": "local_drop", "path": dest,
            "message": f"Copié vers {dest}"}


def _publish_webhook(cfg: dict, video_path: str, title: str, description: str,
                     tags: list[str], thumbnail: str | None) -> dict:
    url = cfg.get("url", "")
    if not url:
        return {"ok": False, "error": "URL webhook non définie"}
    payload = {
        "title": title,
        "description": description,
        "tags": tags,
        "video_path": video_path,
        "video_url": f"/outputs/{os.path.basename(video_path)}",
        "thumbnail": thumbnail,
        "generated_by": "RYME AI",
    }
    try:
        r = requests.post(url, json=payload, timeout=60)
        return {"ok": r.status_code < 400, "type": "webhook",
                "status": r.status_code, "message": f"HTTP {r.status_code}"}
    except Exception as exc:
        return {"ok": False, "type": "webhook", "error": str(exc)}


def _publish_youtube(cfg: dict, video_path: str, title: str, description: str,
                     tags: list[str], thumbnail: str | None) -> dict:
    api_key = cfg.get("api_key", "")
    access_token = cfg.get("access_token", "")
    if not api_key or not access_token:
        return {"ok": False, "error": "api_key et access_token requis pour YouTube"}
    with open(video_path, "rb") as f:
        file_size = os.fstat(f.fileno()).st_size
    part_url = None
    # 1) initiate resumable upload
    try:
        r = requests.post(
            "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status&key=" + api_key,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json; charset=UTF-8",
                "X-Upload-Content-Type": "video/mp4",
                "X-Upload-Content-Length": str(file_size),
            },
            json={
                "snippet": {"title": title, "description": description, "tags": tags},
                "status": {"privacyStatus": cfg.get("privacy", "private")},
            },
            timeout=30,
        )
        if r.status_code not in (200, 201):
            return {"ok": False, "type": "youtube", "error": f"init upload HTTP {r.status_code}: {r.text[:200]}"}
        part_url = r.headers.get("Location")
        if not part_url:
            return {"ok": False, "type": "youtube", "error": "Location header manquant"}
        # 2) upload du fichier en une seule part
        with open(video_path, "rb") as f:
            r2 = requests.put(part_url, data=f, headers={"Content-Type": "video/mp4"}, timeout=3600)
        if r2.status_code in (200, 201):
            vid = r2.json().get("id")
            return {"ok": True, "type": "youtube", "id": vid,
                    "message": f"Vidéo YouTube publiée : {vid}"}
        return {"ok": False, "type": "youtube", "error": f"upload HTTP {r2.status_code}: {r2.text[:200]}"}
    except Exception as exc:
        return {"ok": False, "type": "youtube", "error": str(exc)}


def _publish_twitter(cfg: dict, video_path: str, title: str, description: str,
                     tags: list[str], thumbnail: str | None) -> dict:
    bearer = cfg.get("bearer_token", "")
    api_key = cfg.get("api_key", "")
    api_secret = cfg.get("api_secret", "")
    access_token = cfg.get("access_token", "")
    access_secret = cfg.get("access_secret", "")
    if not all([bearer, api_key, api_secret, access_token, access_secret]):
        return {"ok": False, "error": "tokens X/Twitter requis (bearer + api + access)"}
    # téléversement média (chunked) + publication — version simplifiée
    media_id = None
    try:
        with open(video_path, "rb") as f:
            files = {"media": ("video.mp4", f, "video/mp4")}
            r = requests.post(
                "https://upload.twitter.com/1.1/media/upload.json",
                params={"media_type": "video/mp4"},
                files=files,
                auth=(api_key, api_secret, access_token, access_secret),
                timeout=3600,
            )
        if r.status_code == 200:
            media_id = r.json().get("media_id")
        else:
            return {"ok": False, "type": "twitter", "error": f"média upload HTTP {r.status_code}: {r.text[:200]}"}
        text = description or title
        if tags:
            text = text + " " + " ".join("#" + t.replace(" ", "") for t in tags)
        r2 = requests.post(
            "https://api.twitter.com/2/tweets",
            headers={"Authorization": f"Bearer {bearer}"},
            json={"text": text, "media": {"media_ids": [media_id]}},
            timeout=30,
        )
        if r2.status_code in (200, 201):
            return {"ok": True, "type": "twitter", "id": r2.json().get("data", {}).get("id"),
                    "message": "Tweet publié"}
        return {"ok": False, "type": "twitter", "error": f"tweet HTTP {r2.status_code}: {r2.text[:200]}"}
    except Exception as exc:
        return {"ok": False, "type": "twitter", "error": str(exc)}


def _publish_ftp(cfg: dict, video_path: str, title: str, description: str,
                 tags: list[str], thumbnail: str | None) -> dict:
    host = cfg.get("host", "")
    user = cfg.get("user", "")
    pwd = cfg.get("password", "")
    remote = cfg.get("remote", "/")
    if not (host and user):
        return {"ok": False, "error": "host et user FTP requis"}
    try:
        from ftplib import FTP
        ftp = FTP(host, timeout=60)
        ftp.login(user, pwd)
        try:
            ftp.cwd(remote)
        except Exception:
            pass
        with open(video_path, "rb") as f:
            ftp.storbinary(f"STOR {os.path.basename(video_path)}", f)
        ftp.quit()
        return {"ok": True, "type": "ftp", "message": f"Téléversé sur {host}:{remote}"}
    except Exception as exc:
        return {"ok": False, "type": "ftp", "error": str(exc)}


_DISPATCH = {
    "local_drop": _publish_local_drop,
    "webhook": _publish_webhook,
    "youtube": _publish_youtube,
    "twitter": _publish_twitter,
    "ftp": _publish_ftp,
}


def publish_video(video_path: str, title: str, description: str = "",
                  tags: list[str] | None = None, publisher_ids: list[str] | None = None,
                  thumbnail: str | None = None) -> dict:
    """Publie une vidéo sur les publishers demandés.

    Si publisher_ids est None, publie sur TOUS les publishers configurés.
    Renvoie {results: [...], success: n, failed: m}."""
    tags = tags or []
    pubs = load_config()
    if publisher_ids:
        pubs = [p for p in pubs if p.get("id") in publisher_ids]
    if not pubs:
        return {"results": [], "success": 0, "failed": 0,
                "message": "Aucun publisher configuré. Configurez-en un dans les paramètres."}
    results = []
    for pub in pubs:
        ptype = pub.get("type", "local_drop")
        fn = _DISPATCH.get(ptype)
        if fn is None:
            results.append({"id": pub.get("id"), "type": ptype, "ok": False, "error": "type inconnu"})
            continue
        try:
            res = fn(pub.get("config", {}), video_path, title, description, tags, thumbnail)
            res["id"] = pub.get("id")
            res["name"] = pub.get("name", ptype)
            results.append(res)
            log.info("Publisher %s (%s) : %s", pub.get("name"), ptype, "OK" if res.get("ok") else "ÉCHEC")
        except Exception as exc:
            results.append({"id": pub.get("id"), "type": ptype, "ok": False, "error": str(exc)})
    success = sum(1 for r in results if r.get("ok"))
    return {"results": results, "success": success, "failed": len(results) - success}


def status() -> dict:
    return {
        "available": True,
        "types": PUBLISHER_TYPES,
        "configured": len(load_config()),
        "config_file": str(CONFIG_FILE),
    }
