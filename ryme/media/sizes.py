"""Formats d'image et calculs de dimensions."""
ASPECTS = {"16:9": (16, 9), "9:16": (9, 16), "1:1": (1, 1), "4:3": (4, 3), "3:4": (3, 4), "21:9": (21, 9)}


def snap(v, step=8, lo=256, hi=2048):
    return max(lo, min(hi, int(round(v / step)) * step))


def size_for(aspect: str, long_side: int, step: int = 8):
    a, b = ASPECTS.get(aspect, (16, 9))
    if a >= b:
        w, h = long_side, long_side * b / a
    else:
        h, w = long_side, long_side * a / b
    return snap(w, step), snap(h, step)
