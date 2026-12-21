"""Generate simple 3D models (VRML, stdlib only) for the custom OpenESC footprints and
link them from the .kicad_mod files. Idempotent; run after build_library.py.

Models are schematic-quality blocks built from the footprint pads and the dimensions in the
footprint name, NOT manufacturer CAD. Heights are typical values (flagged in docs/archive/PLACEMENT_NOTES_v0.4.md).
Units in the .wrl are mm; the footprint links them with scale 0.3937 (KiCad wrl unit = 0.1 inch).
"""
import math, re, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
PRETTY = ROOT / "hardware" / "lib" / "OpenESC.pretty"
SHAPES = ROOT / "hardware" / "lib" / "OpenESC.3dshapes"

BLACK, BEIGE, BLUE, GREY, YEL, RED, BRASS, PIN = (
    (0.10, 0.10, 0.10), (0.85, 0.75, 0.55), (0.10, 0.20, 0.55), (0.55, 0.55, 0.55),
    (0.85, 0.70, 0.15), (0.80, 0.10, 0.10), (0.75, 0.60, 0.25), (0.80, 0.80, 0.82))


def box(x0, y0, z0, x1, y1, z1, col):
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (1, 2, 6, 5), (3, 0, 4, 7)]
    return v, f, col


def cyl(cx, cy, z0, z1, r, col, axis="z", n=24):
    """Cylinder; axis z (vertical, centre cx,cy) or x (horizontal from z0..z1 used as x range, at y=cy, centre height cx)."""
    v, f = [], []
    for i in range(n):
        a = 2 * math.pi * i / n
        c, s = r * math.cos(a), r * math.sin(a)
        if axis == "z":
            v += [(cx + c, cy + s, z0), (cx + c, cy + s, z1)]
        else:  # along x between z0 and z1, centre line at y=cy, z=cx
            v += [(z0, cy + c, cx + s), (z1, cy + c, cx + s)]
    for i in range(n):
        j = (i + 1) % n
        f.append((2 * i, 2 * j, 2 * j + 1, 2 * i + 1))
    f.append(tuple(2 * i for i in reversed(range(n))))
    f.append(tuple(2 * i + 1 for i in range(n)))
    return v, f, col


def wrl(parts):
    out = ["#VRML V2.0 utf8"]
    for v, f, col in parts:
        out.append("Shape { appearance Appearance { material Material { diffuseColor %g %g %g } } geometry IndexedFaceSet { solid FALSE coord Coordinate { point [" % col)
        out.append(", ".join("%.3f %.3f %.3f" % p for p in v) + "] } coordIndex [")
        out.append(", ".join(" ".join(str(i) for i in face) + " -1" for face in f) + "] } }")
    return "\n".join(out) + "\n"


def pads_of(text):
    return [(m.group(1), float(m.group(2)), float(m.group(3)), float(m.group(4) or 0))
            for m in re.finditer(r'\(pad "([^"]+)" thru_hole \w+ \(at (-?[\d.]+) (-?[\d.]+)(?: (-?[\d.]+))?\)', text)]


def num(name, key, default):
    m = re.search(key + r"([\d.]+)", name)
    return float(m.group(1)) if m else default


def pin_legs(pads, h, r=0.3):
    # footprint y is down; the model y is up
    return [cyl(x, -y, -3.0, h, r, PIN) for _, x, y, _ in pads]


def model_for(name, text):
    pads = pads_of(text)
    if not pads or name.startswith(("WirePad", "TO-220")):
        return None
    xs = [p[1] for p in pads]
    ys = [-p[2] for p in pads]
    p1 = [p for p in pads if p[0] == "1"][0]
    parts = []
    if name.startswith(("RES-TH_BD", "DO-")):
        bd, L = num(name, "BD", 2.4), num(name, "-L", 6.0)
        a, b = pads[0], pads[1]
        cx, cy = (a[1] + b[1]) / 2, -(a[2] + b[2]) / 2
        r = bd / 2
        col = BLACK if name.startswith("DO-") else BEIGE
        parts += [cyl(a[1], -a[2], -3.0, r, 0.3, PIN), cyl(b[1], -b[2], -3.0, r, 0.3, PIN)]
        parts += [cyl(r, cy, a[1], b[1], 0.3, PIN, axis="x")]
        parts += [cyl(r, cy, cx - L / 2, cx + L / 2, r, col, axis="x")]
        if name.startswith("DO-"):
            # band at the cathode: DO-41 (UF4007) pin 1 = cathode, DO-15 (P6KE33A) pin 1 = anode
            sign = -1 if (p1[1] < cx) == name.startswith("DO-41") else 1
            bx = cx + sign * (L / 2 - 0.9)
            parts += [cyl(r, cy, bx - 0.4, bx + 0.4, r + 0.05, GREY, axis="x")]
    elif name.startswith("CAP-TH_D"):
        d = num(name, "_D", 10.0)
        cx, cy = (min(xs) + max(xs)) / 2, ys[0]
        parts += pin_legs(pads, 0.0) + [cyl(cx, cy, 0, 20.0, d / 2, BLUE)]
        parts += [cyl(cx, cy, 20.0, 20.05, d / 2 - 0.4, GREY)]
    elif name.startswith("CAP-TH_L"):
        L, W = num(name, "_L", 5.5), num(name, "-W", 3.8)
        cx, cy = (min(xs) + max(xs)) / 2, ys[0]
        parts += pin_legs(pads, 0.5) + [box(cx - L / 2, cy - W / 2, 0.5, cx + L / 2, cy + W / 2, 5.5, YEL)]
    elif name.startswith(("DIP", "SPDIP")):
        n = len(pads)
        x0, x1 = min(xs), max(xs)
        y0, y1 = min(ys), max(ys)
        h = 4.8 if n == 14 else 3.7
        parts += pin_legs(pads, 0.5) + [box(x0 + 0.6, y0 - 1.0, 0.5, x1 - 0.6, y1 + 1.0, 0.5 + h, BLACK)]
        parts += [cyl(0, 0, 0.5 + h, 0.5 + h + 0.02, 0.4, GREY)] if False else []
        # pin-1 dot
        parts += [cyl(p1[1] + 1.2, -p1[2] + 0.1, 0.5 + h, 0.5 + h + 0.05, 0.4, GREY)]
    elif name.startswith("LED"):
        cx, cy = (min(xs) + max(xs)) / 2, ys[0]
        parts += pin_legs(pads, 0.0) + [cyl(cx, cy, 0, 7.0, 1.9, RED), box(cx - 2.2, cy - 2.2, 0, cx + 2.2, cy + 2.2, 1.0, RED)]
    elif name.startswith("RES-TH_SBH"):
        parts += pin_legs(pads, 0.5) + [box(min(xs) - 0.5, min(ys) - 0.9, 0.5, max(xs) + 0.5, max(ys) + 0.9, 4.5, BRASS)]
    else:
        return None
    return wrl(parts)


def main():
    """Use the EasyEDA model (tools/fetch_3d.py) where one exists, else a generated block model."""
    import json
    SHAPES.mkdir(parents=True, exist_ok=True)
    n = easy = 0
    for fp in sorted(PRETTY.glob("*.kicad_mod")):
        text = fp.read_text(encoding="utf-8")
        name = fp.stem
        meta_f = SHAPES / (name + ".json")
        off, rot, sc = (0, 0, 0), (0, 0, 0), 0.3937
        if meta_f.exists():
            m = json.loads(meta_f.read_text(encoding="utf-8"))
            off = (m["offset"][0], -m["offset"][1], m["offset"][2])
            rot = (-m["rotate"][0], -m["rotate"][1], -m["rotate"][2])
            easy += 1
        else:
            w = model_for(name, text)
            if w is None:
                continue
            (SHAPES / (name + ".wrl")).write_text(w, encoding="utf-8")
        text = re.sub(r"\n\t\(model [^\n]*\n(?:\t\t[^\n]*\n)*\t\)", "", text)  # drop any earlier model block
        block = ('\n\t(model "${KIPRJMOD}/../lib/OpenESC.3dshapes/%s.wrl"\n\t\t(offset (xyz %g %g %g))\n\t\t(scale (xyz %g %g %g))\n\t\t(rotate (xyz %g %g %g))\n\t)'
                 % ((name,) + tuple(off) + (sc, sc, sc) + tuple(rot)))
        idx = text.rstrip().rfind(")")
        text = text[:idx].rstrip("\n") + block + "\n)\n"
        fp.write_text(text, encoding="utf-8")
        n += 1
    print("3d models:", n, "(EasyEDA:", easy, ")")


if __name__ == "__main__":
    main()
