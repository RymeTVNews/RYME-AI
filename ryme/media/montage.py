"""Montage vidéo avec ffmpeg : assemblage de plans, fondus enchaînés, voix off, sous-titres, musique."""
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from .. import config


class MontageError(Exception):
    pass


def _ff():
    p = config.ffmpeg_path()
    if not p:
        raise MontageError("ffmpeg est introuvable (il est installé par INSTALLER_RYME_AI.bat).")
    return p


def _probe(path) -> float:
    ff = _ff()
    r = subprocess.run([ff, "-hide_banner", "-i", str(path)], capture_output=True, text=True)
    m = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", r.stderr)
    if not m:
        raise MontageError(f"fichier vidéo illisible : {Path(path).name}")
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))


def duration(path) -> float:
    return _probe(path)


def _ts(t):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def _wrap(text, width=42):
    words, lines, cur = text.split(), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        lines.append(cur)
    return "\n".join(lines[:3])


def write_srt(cues, path):
    """cues = [(début, fin, texte)]"""
    out = []
    for i, (a, b, t) in enumerate(cues, 1):
        out.append(f"{i}\n{_ts(a)} --> {_ts(b)}\n{_wrap(t)}\n")
    Path(path).write_text("\n".join(out), encoding="utf-8")


def _encoders():
    forced = os.getenv("RYME_ENCODER", "")
    nv = ["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "21", "-b:v", "0"]
    cpu = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18"]
    if forced == "cpu":
        return [("libx264", cpu)]
    return [("h264_nvenc", nv), ("libx264", cpu)]


XFADES = ("fade", "fadeblack", "fadewhite", "dissolve", "wipeleft", "slideleft", "circleopen", "radial", "pixelize")


def assemble(scenes, out, size=(1280, 720), fps=24, transition=0.5, subtitles=True, music=None, music_volume=0.12, xfade="fade"):
    """scenes = [{"video": chemin, "audio": chemin|None, "text": str|None}].
    Chaque plan est prolongé (dernière image figée) si la voix off est plus longue que lui.
    Renvoie {"path", "duration", "subtitles", "encoder"}."""
    ff = _ff()
    if not scenes:
        raise MontageError("aucun plan à assembler")
    W, H = size
    n = len(scenes)
    T = transition if n > 1 else 0.0
    d_clip = [_probe(s["video"]) for s in scenes]
    d_aud = [(_probe(s["audio"]) if s.get("audio") else 0.0) for s in scenes]
    d = [max(c, a + 0.4) for c, a in zip(d_clip, d_aud)]
    T = min(T, min(d) / 3) if n > 1 else 0.0
    starts, t = [], 0.0
    for i in range(n):
        starts.append(t)
        t += d[i] - T
    total = starts[-1] + d[-1]
    inputs, filt = [], []
    for i, s in enumerate(scenes):
        inputs += ["-i", str(s["video"])]
        extra = d[i] - d_clip[i]
        pad = f",tpad=stop_mode=clone:stop_duration={extra:.3f}" if extra > 0.01 else ""
        filt.append(f"[{i}:v]fps={fps},scale={W}:{H}:force_original_aspect_ratio=decrease,"
                    f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,setsar=1{pad},format=yuv420p[v{i}]")
    last = "v0"
    for i in range(1, n):
        off = starts[i]
        filt.append(f"[{last}][v{i}]xfade=transition={xfade if xfade in XFADES else 'fade'}:duration={T:.3f}:offset={off:.3f}[x{i}]")
        last = f"x{i}"
    cues = []
    a_labels, k = [], n
    for i, s in enumerate(scenes):
        if s.get("audio"):
            inputs += ["-i", str(s["audio"])]
            ms = int((starts[i] + 0.2) * 1000)
            filt.append(f"[{k}:a]aresample=44100,aformat=channel_layouts=stereo,adelay={ms}|{ms}[a{i}]")
            a_labels.append(f"[a{i}]")
            k += 1
        if s.get("text") and s.get("audio"):
            cues.append((starts[i] + 0.2, starts[i] + 0.2 + d_aud[i], s["text"]))
        elif s.get("text"):
            cues.append((starts[i] + 0.2, starts[i] + max(1.0, d[i] - 0.3), s["text"]))
    if music:
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        filt.append(f"[{k}:a]aresample=44100,aformat=channel_layouts=stereo,volume={music_volume}[mus]")
        a_labels.append("[mus]")
    amap = []
    if a_labels:
        filt.append("".join(a_labels) + f"amix=inputs={len(a_labels)}:normalize=0:duration=longest,atrim=0:{total:.3f}[aout]")
        amap = ["-map", "[aout]", "-c:a", "aac", "-b:a", "192k"]
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)

    def run(with_subs):
        with tempfile.TemporaryDirectory() as tmp:   # sous-titres : chemin relatif (évite les « C: » de Windows dans le filtre)
            fl = list(filt)
            vlabel = last
            if with_subs and cues:
                write_srt(cues, Path(tmp) / "subs.srt")
                fl.append(f"[{last}]subtitles=subs.srt:force_style='FontName=Arial,FontSize=20,Outline=2,Shadow=0,MarginV=28'[vs]")
                vlabel = "vs"
            err = ""
            for name, enc in _encoders():
                cmd = [ff, "-y", "-hide_banner", "-loglevel", "error", *inputs, "-filter_complex", ";".join(fl),
                       "-map", f"[{vlabel}]", *amap, *enc, "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-t", f"{total:.3f}", str(out)]
                r = subprocess.run(cmd, capture_output=True, text=True, cwd=tmp, timeout=1800)
                if r.returncode == 0 and out.is_file() and out.stat().st_size > 0:
                    return name, ""
                err = r.stderr[-400:]
            return None, err

    enc, err = run(subtitles)
    used_subs = bool(subtitles and cues)
    if enc is None and used_subs:   # ffmpeg sans sous-titres (libass) : on refait sans
        enc, err = run(False)
        used_subs = False
    if enc is None:
        raise MontageError("le montage a échoué : " + err.strip()[-250:])
    return {"path": str(out), "duration": round(total, 2), "subtitles": used_subs, "encoder": enc}


GRADE_FILTER = "eq=contrast=1.06:saturation=1.12:gamma=0.98,unsharp=5:5:0.7:5:5:0.0,noise=alls=2:allf=t"   # finition « cinéma » : contraste, couleurs, netteté, léger grain


def finish(path, grade=True):
    """Finition d'une vidéo terminée (étalonnage + netteté, qualité d'encodage élevée). Le fichier est remplacé ; en cas d'échec il reste tel quel."""
    path = Path(path)
    if not grade:
        return False
    tmp = path.with_name("_fin_" + path.name)
    for name, enc in _encoders():
        enc = [("14" if e == "18" else e) for e in enc]   # CRF plus bas = meilleure qualité
        r = subprocess.run([_ff(), "-y", "-hide_banner", "-loglevel", "error", "-i", str(path), "-vf", GRADE_FILTER, *enc, "-pix_fmt", "yuv420p",
                            "-c:a", "copy", "-movflags", "+faststart", str(tmp)], capture_output=True, text=True, timeout=1800)
        if r.returncode == 0 and tmp.is_file() and tmp.stat().st_size > 0:
            tmp.replace(path)
            return True
    tmp.unlink(missing_ok=True)
    return False


KB_MODES = ("in", "pan_right", "out", "pan_left")


def ken_burns(image, out, seconds=5, size=(1280, 720), fps=24, mode="in"):
    """Anime une image fixe (zoom ou panoramique lent) -> MP4. Édition Compact : pas de génération vidéo par IA."""
    ff = _ff()
    W, H = size
    n = max(1, int(round(seconds * fps)))
    if mode == "out":
        z, x, y = "if(eq(on,0),1.25,max(zoom-0.0009,1.0))", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    elif mode == "pan_right":
        z, x, y = "1.18", f"(iw-iw/zoom)*on/{n}", "ih/2-(ih/zoom/2)"
    elif mode == "pan_left":
        z, x, y = "1.18", f"(iw-iw/zoom)*(1-on/{n})", "ih/2-(ih/zoom/2)"
    else:
        z, x, y = "min(zoom+0.0009,1.25)", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    vf = (f"scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,crop={W * 2}:{H * 2},"
          f"zoompan=z='{z}':x='{x}':y='{y}':d={n}:s={W}x{H}:fps={fps},format=yuv420p")
    err = ""
    for name, enc in _encoders():
        cmd = [ff, "-y", "-hide_banner", "-loglevel", "error", "-i", str(image), "-vf", vf, "-frames:v", str(n), *enc,
               "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        if r.returncode == 0 and Path(out).is_file() and Path(out).stat().st_size > 0:
            return str(out)
        err = r.stderr[-300:]
    raise MontageError("l'animation de l'image a échoué : " + err.strip()[-200:])
