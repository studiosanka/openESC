"""Convert an EasyEDA/LCSC footprint (JSON shape strings) to a KiCad footprint.

EasyEDA units are 10 mil (0.254 mm); Y axis points down, same as KiCad. The
footprint origin is moved to pad 1 (KiCad THT convention).
"""
import math
import re

from kicadlib import Fp

U = 0.254


def _num(s, d=0.0):
    try:
        return float(s)
    except (ValueError, TypeError):
        return d


def convert(name, shapes, descr=""):
    pads, lines, circles, arcs = [], [], [], []
    for sh in shapes:
        t = sh.split("~")
        k = t[0]
        if k == "PAD":
            pads.append(t)
        elif k == "TRACK" and t[2] == "3":  # layer 3 = top silkscreen
            pts = [float(v) for v in re.split(r"[ ,]+", t[4].strip()) if v]
            sw = _num(t[1], 1) * U
            lines.append((sw, pts))
        elif k == "CIRCLE" and t[5] == "3":
            circles.append((float(t[1]), float(t[2]), float(t[3]), _num(t[4], 1) * U))
        elif k == "ARC" and t[2] == "3":
            arcs.append((_num(t[1], 1) * U, t[4]))
    if not pads:
        raise ValueError("no pads in %s" % name)
    p1 = next((p for p in pads if p[8] == "1"), pads[0])
    ox, oy = float(p1[2]), float(p1[3])

    fp = Fp(name, descr=descr, tags="LCSC EasyEDA")

    def X(v):
        return (v - ox) * U

    def Y(v):
        return (v - oy) * U

    for p in pads:
        shape, cx, cy, w, h, layer, num, hole_r = p[1], float(p[2]), float(p[3]), float(p[4]), float(p[5]), p[6], p[8], _num(p[9])
        rot = _num(p[11]) if len(p) > 11 else 0.0
        hole_len = _num(p[13]) if len(p) > 13 else 0.0
        plated = (p[15] != "N") if len(p) > 15 else True
        kshape = {"ELLIPSE": "circle", "RECT": "rect", "OVAL": "oval"}.get(shape, "rect")
        W, H = w * U, h * U
        if kshape == "circle":
            H = W
        drill = hole_r * 2 * U if hole_r > 0 else None
        d_oval = None
        if drill and hole_len > 0:
            d_oval = (drill, hole_len * U)
            if rot in (90, 270):
                d_oval = (d_oval[1], d_oval[0])
        if drill is None:
            fp.attr = "smd"
        fp.pad(num, kshape, X(cx), Y(cy), W, H, drill=drill, drill_oval=d_oval,
               rot=rot if kshape != "circle" else 0, plated=plated)

    for sw, pts in lines:
        for i in range(0, len(pts) - 2, 2):
            fp.line(X(pts[i]), Y(pts[i + 1]), X(pts[i + 2]), Y(pts[i + 3]), width=max(sw, 0.12))
    for cx, cy, r, sw in circles:
        fp.circle(X(cx), Y(cy), r * U, width=max(sw, 0.12))
    for sw, path in arcs:
        m = re.match(r"M\s*([-\d.]+)[ ,]+([-\d.]+)\s*A\s*([-\d.]+)[ ,]+([-\d.]+)\s+[-\d.]+\s+(\d)\s+(\d)\s+([-\d.]+)[ ,]+([-\d.]+)", path.strip())
        if not m:
            continue
        x1, y1, rx, ry, large, sweep, x2, y2 = (float(m.group(i)) for i in (1, 2, 3, 4, 5, 6, 7, 8))
        # approximate the (usually tiny pin-1 marker) arc with its chord + small circle
        fp.circle(X((x1 + x2) / 2), Y((y1 + y2) / 2), max(rx, 0.5) * U, width=max(sw, 0.12))
    return fp
