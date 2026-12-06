"""Faux moteur de voix : écrit des WAV de la durée du texte (pour tester sans XTTS)."""
import argparse, json, math, struct, wave
ap = argparse.ArgumentParser(); ap.add_argument("--ref"); ap.add_argument("--lang"); ap.add_argument("--jobs"); ap.add_argument("--vitesse")
a = ap.parse_args()
for j in json.load(open(a.jobs, encoding="utf-8")):
    n = int(16000 * max(0.5, len(j["text"]) / 15))
    with wave.open(j["out"], "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes(b"".join(struct.pack("<h", int(6000 * math.sin(i / 9))) for i in range(n)))
