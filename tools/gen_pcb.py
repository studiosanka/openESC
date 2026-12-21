#!/usr/bin/env python3
"""LEGACY (dsPIC design, v0.4). DO NOT RUN: the board is now laid out by hand in KiCad and the placement tables
below do not match design B. Kept for history.

Draft the OpenESC PCB: panel outline + part placement (no routing).

    python tools/gen_pcb.py            # after gen_schematic.py; writes hardware/openesc/openesc.kicad_pcb

Reads the netlist exported from the schematic (kicad-cli), takes each footprint from hardware/lib/OpenESC.pretty
or the stock KiCad library, assigns pad nets, places every part from the tables below, draws the panel outline
(two halves, 3 mouse-bite tabs) and checks courtyards and board edges. No tracks, no zones.

Frame: half-local coordinates, mm, origin top-left of each half, y down. The logic half is the top half of the
panel and its snap edge is its BOTTOM edge; the power half is the bottom half and its snap edge is its TOP edge.
A part's origin is its footprint origin (pad 1 for most parts), rotation is CCW in degrees as in KiCad.

Safety: refuses to overwrite a board that was saved by KiCad and already holds footprints (pass --force).
"""
import math
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sexpr  # noqa: E402
from sexpr import Sym  # noqa: E402
from run_checks import CLI, HW, NAME, PRJ  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
NS = uuid.UUID("5a11c0de-0e5c-4e5c-9e5c-0000000000b2")
W, GAP = 60.0, 3.0                    # board width and snap gap
ROW_PITCH = 13.1                      # phase-row pitch (13.6 before; FET rows are in different x columns, only the 10 mm tabs set it)
DY = 2 * (13.6 - ROW_PITCH)           # how far everything below the FET rows moves up
HL, HP = 56.0 - DY, 68.0 - DY                   # logic / power half heights (they need not match; the header pins must align)
CORNER_R = 3.0                        # fillet of the outer board corners
for _a in sys.argv:
    if _a.startswith("--hl="):
        HL = float(_a[5:])
    if _a.startswith("--hp="):
        HP = float(_a[5:])
SIZE = {"logic": HL, "power": HP}
OX, OY = 100.0, 100.0                 # panel origin on the sheet
LOGIC_Y, POWER_Y = 0.0, HL + GAP      # panel y of each half's top edge
TABS = (30.0,)                       # one wide mouse-bite tab, centre x
TAB_W = 20.0
REV, DATE = "v0.4", "17 DEC 2026"
FPDIR = Path(CLI).parent.parent / "share" / "kicad" / "footprints"


def U(*k):
    return str(uuid.uuid5(NS, "/".join(map(str, k))))


# ------------------------------------------------------------------------------------------------ netlist
def read_netlist():
    net = ROOT / "reports" / "openesc.net"
    net.parent.mkdir(exist_ok=True)
    subprocess.run([CLI, "sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(net),
                    str(PRJ / (NAME + ".kicad_sch"))], capture_output=True, text=True)
    t = sexpr.parse(net.read_text(encoding="utf-8"))
    comps = {}
    for c in sexpr.find(sexpr.first(t, "components"), "comp"):
        ref = sexpr.first(c, "ref")[1]
        sp = sexpr.first(c, "sheetpath")
        comps[ref] = dict(value=sexpr.first(c, "value")[1], fp=sexpr.first(c, "footprint")[1],
                          path=sexpr.first(sp, "tstamps")[1].rstrip("/") + "/" + sexpr.first(c, "tstamps")[1],
                          sheet=sexpr.first(c, "property" ) and "", build="")
        for fl in sexpr.find(sexpr.first(c, "fields") or [], "field"):
            if len(fl) > 2:
                comps[ref].setdefault("fields", {})[sexpr.first(fl, "name")[1]] = fl[2]
        for p in sexpr.find(c, "property"):
            nm = sexpr.first(p, "name")[1]
            if nm == "Sheetname":
                comps[ref]["sheet"] = sexpr.first(p, "value")[1]
            if nm == "Sheetfile":
                comps[ref]["sheetfile"] = sexpr.first(p, "value")[1]
    pinnet = {}
    names = []
    for n in sexpr.find(sexpr.first(t, "nets"), "net"):
        nm = sexpr.first(n, "name")[1]
        names.append(nm)
        for nd in sexpr.find(n, "node"):
            pinnet[(sexpr.first(nd, "ref")[1], sexpr.first(nd, "pin")[1])] = nm
    codes = {nm: i + 1 for i, nm in enumerate(sorted(set(names)))}
    return comps, pinnet, codes


# ------------------------------------------------------------------------------------------------ footprints
def load_fp(spec):
    lib, name = spec.split(":")
    p = (HW / "lib" / "OpenESC.pretty" / (name + ".kicad_mod")) if lib == "OpenESC" else (FPDIR / (lib + ".pretty") / (name + ".kicad_mod"))
    return sexpr.parse(p.read_text(encoding="utf-8"))


def local_bbox(fp, name):
    xs, ys = [], []
    for c in sexpr.find(fp, "fp_line") + sexpr.find(fp, "fp_rect"):
        if sexpr.first(c, "layer")[1] == "F.CrtYd":
            for k in ("start", "end"):
                xs.append(float(sexpr.first(c, k)[1]))
                ys.append(float(sexpr.first(c, k)[2]))
    if xs:
        return min(xs), min(ys), max(xs), max(ys)
    r = 3.0 if "MountingHole" in name else 1.7 if "TestPoint" in name else 0.75
    return -r, -r, r, r


def rot_pt(x, y, rot):
    a = math.radians(rot)
    return x * math.cos(a) + y * math.sin(a), -x * math.sin(a) + y * math.cos(a)


def rbox(bb, rot):
    pts = [rot_pt(x, y, rot) for x in (bb[0], bb[2]) for y in (bb[1], bb[3])]
    return min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)


# ------------------------------------------------------------------------------------------------ placement engine
PLACE = {}   # ref -> (half, x, y, rot, side)
GEOM = {}    # ref -> dict(court=(x0,y0,x1,y1) local, pads=[(thru, x, y, w, h)])
PAD_GAP = 0.35        # min copper gap between pads of different parts (through-hole pads exist on both sides)
EDGE_PAD = 0.55       # pad edge to board edge
EDGE_CRT = 0.25       # courtyard to board edge
POWER_BACK_MIN_Y = 50.0 - DY   # power half: back-side parts only below the FET rows (the thermal plate sits under them)


def part_geometry(ref, comp, fp):
    name = comp["fp"]
    pads = []
    for c in sexpr.find(fp, "pad"):
        typ = c[2]
        if typ == "np_thru_hole" and "TO-220" in name:
            continue  # tab hole comes from H1xx
        at = sexpr.first(c, "at")
        w, h = float(sexpr.first(c, "size")[1]), float(sexpr.first(c, "size")[2])
        ang = float(at[3]) if len(at) > 3 else 0.0
        if int(round(ang)) % 180 == 90:
            w, h = h, w
        if re.match(r"H10[1-6]$", ref):
            w = h = 4.4
        if "MountingHole_3.2mm_M3" == name.split(":")[1]:
            w = h = 6.0   # spec: 6 mm copper keep-out around the mounting holes
        if "NetTie" in name:
            w, h = 1.6, 0.9   # the pads are joined by a copper polygon
        pads.append((typ != "smd", float(at[1]), float(at[2]), w, h))
    court = (-0.1, -0.1, 0.1, 0.1) if re.match(r"H10[1-6]$", ref) else local_bbox(fp, name)
    return dict(court=court, pads=pads)


def mirror_x(bb):
    return (-bb[2], bb[1], -bb[0], bb[3])


def abs_geom(ref, x, y, rot, side):
    g = GEOM[ref]
    cb = g["court"]
    if side == "B":
        cb = mirror_x(cb)
    court = rbox(cb, rot)
    court = (court[0] + x, court[1] + y, court[2] + x, court[3] + y)
    pads = []
    for thru, px, py, w, h in g["pads"]:
        if side == "B":
            px = -px
        qx, qy = rot_pt(px, py, rot)
        if int(round(rot)) % 180 == 90:
            w, h = h, w
        pads.append((thru, side, x + qx - w / 2, y + qy - h / 2, x + qx + w / 2, y + qy + h / 2))
    return court, pads


TABPAIR = {"H%d" % (101 + i): "Q%d" % (101 + i) for i in range(6)}


def in_fillet(px, py, Hh, margin):
    """True if the point lies in a rounded corner region of a half, closer to the edge than margin."""
    r = CORNER_R
    for cx in (r, W - r):
        for cy in (r, Hh - r):
            if (px < r if cx == r else px > W - r) and (py < r if cy == r else py > Hh - r):
                if math.hypot(px - cx, py - cy) > r - margin:
                    return True
    return False


def overlap1d(a0, a1, b0, b1, gap=0.0):
    return min(a1, b1) - max(a0, b0) > -gap + 1e-9


FLAT = {"U205", "U206"}   # TO-220 regulators laid flat on the board


def conflicts(ref, half, x, y, rot, side, ignore=()):
    """True if this placement breaks a rule against what is already placed."""
    court, pads = abs_geom(ref, x, y, rot, side)
    Hh = SIZE[half]
    for (thru, sd, a0, b0, a1, b1) in pads:
        if a0 < EDGE_PAD or b0 < EDGE_PAD or a1 > W - EDGE_PAD or b1 > Hh - EDGE_PAD:
            return True
        if any(in_fillet(px, py, Hh, EDGE_PAD) for px in (a0, a1) for py in (b0, b1)):
            return True
    if court[0] < EDGE_CRT or court[1] < EDGE_CRT or court[2] > W - EDGE_CRT or court[3] > Hh - EDGE_CRT:
        return True
    if any(in_fillet(px, py, Hh, EDGE_CRT) for px in (court[0], court[2]) for py in (court[1], court[3])):
        return True
    if half == "power" and side == "B" and court[1] < POWER_BACK_MIN_Y:
        return True
    for other, (oh, ox, oy, orot, oside) in PLACE.items():
        if oh != half or other in ignore or other == ref or TABPAIR.get(ref) == other or TABPAIR.get(other) == ref:
            continue
        oc, op = abs_geom(other, ox, oy, orot, oside)
        # a TO-220 lying flat must not sit on solder points: no through-hole pad of any other part, on either
        # side, may fall under its body (courtyard)
        for (fc, fside, tp) in ((court, side, op), (oc, oside, pads)):
            fref = ref if fc is court else other
            if fref in FLAT:
                for (t2, s2, c0, d0, c1, d1) in tp:
                    if t2 and overlap1d(c0, c1, fc[0], fc[2], 0.4) and overlap1d(d0, d1, fc[1], fc[3], 0.4):
                        return True
        if oside == side and overlap1d(court[0], court[2], oc[0], oc[2], 0.05) and overlap1d(court[1], court[3], oc[1], oc[3], 0.05):
            return True
        if not (overlap1d(court[0], court[2], oc[0], oc[2], 4) and overlap1d(court[1], court[3], oc[1], oc[3], 4)):
            continue
        for (t1, s1, a0, b0, a1, b1) in pads:
            for (t2, s2, c0, d0, c1, d1) in op:
                if not (t1 or t2) and s1 != s2:
                    continue
                if overlap1d(a0, a1, c0, c1, PAD_GAP) and overlap1d(b0, b1, d0, d1, PAD_GAP):
                    return True
    return False


def put(ref, half, x, y, rot=0, side="F"):
    assert ref not in PLACE, "placed twice: " + ref
    PLACE[ref] = (half, x, y, rot, side)


def centre(ref):
    half, x, y, rot, side = PLACE[ref]
    c, _ = abs_geom(ref, x, y, rot, side)
    return (c[0] + c[2]) / 2, (c[1] + c[3]) / 2


def near(ref, half, target, sides="BF", rots=(0, 90), radius=45.0, step=0.5):
    """Place ref on the closest free spot to target (centre of its courtyard), trying the sides in order."""
    tx, ty = target
    cands = []
    n = int(radius / step)
    for ix in range(-n, n + 1):
        for iy in range(-n, n + 1):
            d = ix * ix + iy * iy
            if d <= n * n:
                cands.append((d, ix * step, iy * step))
    cands.sort()
    for d, dx, dy in cands:
        for side in sides:
            for rot in rots:
                cb = GEOM[ref]["court"]
                if side == "B":
                    cb = mirror_x(cb)
                bb = rbox(cb, rot)
                x = tx + dx - (bb[0] + bb[2]) / 2
                y = ty + dy - (bb[1] + bb[3]) / 2
                if not conflicts(ref, half, x, y, rot, side):
                    PLACE[ref] = (half, x, y, rot, side)
                    return
    raise SystemExit("no free spot for %s near %s in %s half" % (ref, target, half))


def fixed(ref, half, x, y, rot=0, side="F"):
    put(ref, half, x, y, rot, side)


def plan():
    # ======================================================= power half
    # header pins must align when the logic board is turned 180 deg onto the power board: J20x = c - J10x
    j101 = (16.0, 3.0)
    j102 = (29.0, 51.5 - DY)
    cx, cy = W, HL - 0.5
    fixed("J101", "power", j101[0], j101[1], 90)
    fixed("J102", "power", j102[0], j102[1], 90)
    for i, yc in enumerate((14.8, 14.8 + ROW_PITCH, 14.8 + 2 * ROW_PITCH)):   # phase rows: hi FET (tab left) | gate parts | lo FET (tab right)
        qh, ql, hh, hl = "Q%d" % (101 + 2 * i), "Q%d" % (102 + 2 * i), "H%d" % (101 + 2 * i), "H%d" % (102 + 2 * i)
        put(qh, "power", 20.0, yc + 2.54, 90)
        put(hh, "power", 20.0 - 16.66, yc)
        put(ql, "power", 40.0, yc - 2.54, 270)
        put(hl, "power", 40.0 + 16.66, yc)
        for ref, x, dy in (("R%d" % (101 + 2 * i), 22.4, 5.25), ("D%d" % (101 + 2 * i), 25.2, 4.35), ("R%d" % (107 + 2 * i), 28.4, 5.25),
                           ("R%d" % (108 + 2 * i), 31.6, 5.25), ("D%d" % (102 + 2 * i), 34.85, 4.35), ("R%d" % (102 + 2 * i), 37.6, 5.25)):
            put(ref, "power", x, yc - dy, 270)
    # bottom strip
    fixed("RS101", "power", 26.0, 56.5 - DY)
    for k, ref in enumerate(("P101", "P102")):
        near(ref, "power", (9.0 + 6.2 * k, HP - 5.0), "F", (0,))
    for k, ref in enumerate(("P103", "P104", "P105")):
        near(ref, "power", (37.0 + 6.2 * k, HP - 5.0), "F", (0,))
    near("D107", "power", (43.0, 57.0 - DY), "FB")
    for k, ref in enumerate(("C103", "C104", "C105")):
        near(ref, "power", (40.0 + 7.5 * k, 56.0 - DY), "FB")
    for k, (rt, rb) in enumerate((("R113", "R114"), ("R115", "R116"), ("R117", "R118"))):
        near(rt, "power", (12.0 + 18.0 * k, 52.0 - DY), "BF", (0, 90))
        near(rb, "power", (12.0 + 18.0 * k, 52.0 - DY), "BF", (0, 90))
    for k, ref in enumerate(("TP4", "TP5", "TP6")):
        near(ref, "power", (24.0 + 8.0 * k, 59.0 - DY), "F")
    near("NT101", "power", centre("RS101"), "F")
    near("NT102", "power", centre("RS101"), "F")
    # ======================================================= logic half (snap edge = bottom)
    fixed("J201", "logic", cx - j101[0], cy - j101[1], 270, "B")
    fixed("J202", "logic", cx - j102[0], cy - j102[1], 270, "B")
    fixed("U201", "logic", 13.0, 17.0)
    fixed("J203", "logic", 50.0, 3.0)
    yd = HL - 10.5         # driver column bottom
    for k, u in enumerate(("U202", "U203", "U204")):
        fixed(u, "logic", 10.0 + 10.6 * k, yd, 90)
    fixed("U205", "logic", 38.0, yd + 2.5)
    fixed("U206", "logic", 49.0, yd + 2.5)
    for k, u in enumerate(("U202", "U203", "U204")):
        c = centre(u)
        # one tidy column per driver: the four caps stacked on the back between the DIP pin rows, same x for all
        for j, r in enumerate(("C%d" % (204 + k), "C%d" % (207 + k), "C%d" % (210 + k), "C%d" % (201 + k))):
            near(r, "logic", (c[0], c[1] + (j - 1.5) * 6.9), "B", (90,))
        near("D%d" % (201 + k), "logic", (c[0], c[1] - 17.0), "FB", (90, 0))
    cu = centre("U201")
    for r in ("C217", "C218", "C216", "C215"):
        near(r, "logic", cu, "BF", (0, 90))
    c5 = centre("U205")
    near("C213", "logic", c5, "BF")
    near("C214", "logic", centre("U206"), "BF")
    # MCU passives: one row on the back along the centre line between the U201 pin rows, same y and rotation
    yrow = cu[1]
    for r, x in (("R203", 21.0), ("R204", 34.5), ("C219", 44.0)):
        near(r, "logic", (x, yrow), "B", (0,))
    for r, x in (("R205", 21.0), ("R208", 34.5)):
        near(r, "logic", (x, yrow + 7.0), "B", (0,))
    for r, x in (("R209", 34.5), ("R201", 21.0), ("R202", 47.0)):
        near(r, "logic", (x, yrow - 7.0 if r == "R201" else yrow + 14.0), "BF", (0,))
    for k, r in enumerate(("P201", "P202", "P203")):
        near(r, "logic", (38.0 + 6.2 * k, 28.0), "F")
    for k, r in enumerate(("TP1", "TP2", "TP3", "TP7", "TP9")):
        near(r, "logic", (8.0 + 6 * k, 34.0), "F")


# ------------------------------------------------------------------------------------------------ build
def absolute(ref):
    half, x, y, rot, side = PLACE[ref]
    return OX + x, OY + (LOGIC_Y if half == "logic" else POWER_Y) + y, rot, side


def flip_layers(node):
    if isinstance(node, list):
        if node and node[0] in ("layer", "layers"):
            return [node[0]] + [("B." + a[2:] if isinstance(a, str) and a.startswith("F.") else a) for a in node[1:]]
        if node and node[0] == "effects":
            return [flip_layers(n) for n in node] + [["justify", Sym("mirror")]]
        return [flip_layers(n) for n in node]
    return node


def mirror_x_node(node):
    """Mirror a footprint's geometry about its Y axis (what KiCad does when a part is flipped to the back)."""
    def num(v):
        return Sym("%g" % (-float(v)))
    if not isinstance(node, list):
        return node
    if node and node[0] in ("start", "end", "mid", "center", "xy") and len(node) >= 3:
        return [node[0], num(node[1])] + node[2:]
    if node and node[0] == "at" and len(node) >= 3:
        r = [node[0], num(node[1]), node[2]]
        if len(node) > 3:
            r.append(num(node[3]) if False else node[3])
        return r
    return [mirror_x_node(n) for n in node]


def build_fp(ref, comp, fp, pinnet, codes):
    name = comp["fp"]
    children = [c for c in fp[2:] if not (isinstance(c, list) and c and c[0] in ("version", "generator", "generator_version", "layer", "uuid"))]
    out = []
    for c in children:
        if isinstance(c, list) and c[0] == "pad" and "np_thru_hole" in c and "TO-220" in name:
            continue  # the tab hole comes from H1xx (PTH, tied to the tab net); see spec 3.6
        if re.match(r"H10[1-6]$", ref):  # PTH tied to the FET tab net, inside the FET courtyard by design
            if isinstance(c, list) and c[0] in ("fp_line", "fp_rect", "fp_circle", "fp_arc") and sexpr.first(c, "layer")[1].endswith("CrtYd"):
                continue
            if isinstance(c, list) and c[0] == "pad":
                c = [Sym("4.4") if False else (["size", Sym("4.4"), Sym("4.4")] if isinstance(n, list) and n[0] == "size" else n) for n in c]
        if isinstance(c, list) and c[0] == "pad":
            c = list(c)
            nn = pinnet.get((ref, c[1]))
            if nn is not None:
                c.append(["net", Sym(codes[nn]), nn])
        if isinstance(c, list) and c[0] == "property":
            c = list(c)
            if c[1] == "Reference":
                c[2] = ref
            elif c[1] == "Value":
                c[2] = comp["value"]
            elif c[1] in comp.get("fields", {}):
                c[2] = comp["fields"][c[1]]
        out.append(c)
    have = {c[1] for c in out if isinstance(c, list) and c[0] == "property"}
    for k, v in comp.get("fields", {}).items():
        if k not in have and k not in ("Reference", "Value"):
            out.append(["property", k, v, ["at", Sym("0"), Sym("0"), Sym("0")], ["layer", "F.Fab"], ["hide", Sym("yes")],
                        ["effects", ["font", ["size", Sym("1.27"), Sym("1.27")]]]])
    if re.match(r"(H|P|TP|NT)\d", ref):
        for c in out:
            if isinstance(c, list) and c[0] == "attr" and "exclude_from_bom" not in c:
                c.append(Sym("exclude_from_bom"))
    x, y, rot, side = absolute(ref)
    at = ["at", Sym("%.4f" % x), Sym("%.4f" % y)] + ([Sym("%g" % rot)] if rot else [])
    head = ["footprint", name, ["layer", "B.Cu" if side == "B" else "F.Cu"], ["uuid", U("fp", ref)], at]
    tail = [["path", "/" + comp["path"]], ["sheetname", comp.get("sheet", "")], ["sheetfile", comp.get("sheetfile", "")]]
    if side == "B":
        out = [mirror_x_node(c) for c in out]
    node = head + out + tail
    return flip_layers(node) if side == "B" else node


def fillet(verts, radii):
    """Polygon with rounded corners -> list of ('line', a, b) and ('arc', start, mid, end) in order."""
    n = len(verts)
    cuts = []
    for k, v in enumerate(verts):
        r = radii[k]
        if r <= 0:
            cuts.append((v, v, None))
            continue
        p, q = verts[k - 1], verts[(k + 1) % n]
        u1 = ((p[0] - v[0]), (p[1] - v[1]))
        u2 = ((q[0] - v[0]), (q[1] - v[1]))
        l1, l2 = math.hypot(*u1), math.hypot(*u2)
        u1, u2 = (u1[0] / l1, u1[1] / l1), (u2[0] / l2, u2[1] / l2)
        t1 = (v[0] + u1[0] * r, v[1] + u1[1] * r)
        t2 = (v[0] + u2[0] * r, v[1] + u2[1] * r)
        c = (v[0] + (u1[0] + u2[0]) * r, v[1] + (u1[1] + u2[1]) * r)
        d = math.hypot(v[0] - c[0], v[1] - c[1])
        mid = (c[0] + (v[0] - c[0]) / d * r, c[1] + (v[1] - c[1]) / d * r)
        cuts.append((t1, t2, mid))
    segs = []
    for k in range(n):
        t1, t2, mid = cuts[k]
        if mid is not None:
            segs.append(("arc", t1, mid, t2))
        nxt = cuts[(k + 1) % n]
        if (t2[0], t2[1]) != (nxt[0][0], nxt[0][1]):
            segs.append(("line", t2, nxt[0]))
    return segs


def outline():
    ex = []
    n = 0

    def stroke(layer, w):
        return "(stroke (width %s) (type default)) (layer \"%s\")" % (w, layer)

    def line(a, b, layer="Edge.Cuts", w=0.05):
        nonlocal n
        n += 1
        return '\t(gr_line (start %.3f %.3f) (end %.3f %.3f) %s (uuid "%s"))' % (OX + a[0], OY + a[1], OX + b[0], OY + b[1], stroke(layer, w), U("edge", n))

    def arc(a, m, b):
        nonlocal n
        n += 1
        return '\t(gr_arc (start %.3f %.3f) (mid %.3f %.3f) (end %.3f %.3f) %s (uuid "%s"))' % (
            OX + a[0], OY + a[1], OX + m[0], OY + m[1], OX + b[0], OY + b[1], stroke("Edge.Cuts", 0.05), U("edge", n))
    y1, y2, tot = HL, HL + GAP, HL + GAP + HP
    xs = [0.0]
    for c in TABS:
        xs += [c - TAB_W / 2, c + TAB_W / 2]
    xs.append(W)
    # outer outline, clockwise from the logic half top-left; the 8 outer corners of the two halves are filleted
    verts = [(0, 0), (W, 0), (W, y1), (xs[-2], y1), (xs[-2], y2), (W, y2), (W, tot), (0, tot), (0, y2), (xs[1], y2), (xs[1], y1), (0, y1)]
    radii = [CORNER_R, CORNER_R, CORNER_R, 0, 0, CORNER_R, CORNER_R, CORNER_R, CORNER_R, 0, 0, CORNER_R]
    for sg in fillet(verts, radii):
        ex.append(line(sg[1], sg[2]) if sg[0] == "line" else arc(sg[1], sg[2], sg[3]))
    # closed slots between tabs
    for k in range(len(TABS) - 1):
        a, b = TABS[k] + TAB_W / 2, TABS[k + 1] - TAB_W / 2
        r = [(a, y1), (b, y1), (b, y2), (a, y2)]
        for p, q2 in zip(r, r[1:] + r[:1]):
            ex.append(line(p, q2))
    ex.append(line((-2, y1 + GAP / 2), (W + 2, y1 + GAP / 2), "Dwgs.User", 0.1))
    holes = []
    for c in TABS:
        for k in range(int(TAB_W / 0.8) + 1):
            holes.append('\t(footprint "MountingHole:MountingHole_0.5mm_Bite" (layer "F.Cu") (uuid "%s") (at %.3f %.3f) '
                         '(attr exclude_from_pos_files exclude_from_bom board_only) '
                         '(pad "" np_thru_hole circle (at 0 0) (size 0.5 0.5) (drill 0.5) (layers "*.Cu" "*.Mask") (uuid "%s")))'
                         % (U("bite", c, k), OX + c - TAB_W / 2 + 0.8 * k, OY + y1 + 0.25, U("bitepad", c, k)))
    return ex + holes


def main():
    force = "--force" in sys.argv
    pcb_path = PRJ / (NAME + ".kicad_pcb")
    if pcb_path.exists() and not force:
        old = pcb_path.read_text(encoding="utf-8")
        if '(generator "pcbnew")' in old and "(footprint " in old:
            sys.exit("%s was saved by KiCad and holds footprints; refusing to overwrite (use --force)" % pcb_path.name)
    comps, pinnet, codes = read_netlist()
    fps, bbs = {}, {}
    for ref, c in comps.items():
        fps[ref] = load_fp(c["fp"])
        bbs[ref] = local_bbox(fps[ref], c["fp"])
    for ref, c in comps.items():
        GEOM[ref] = part_geometry(ref, c, fps[ref])
    plan()
    missing = set(comps) - set(PLACE)
    extra = set(PLACE) - set(comps)
    if missing or extra:
        sys.exit("placement mismatch: unplaced %s, unknown %s" % (sorted(missing), sorted(extra)))
    problems = 0
    for ref, (half, x, y, rot, side) in sorted(PLACE.items()):
        if conflicts(ref, half, x, y, rot, side):
            print("  conflict: %s (%s half, side %s)" % (ref, half, side))
            problems += 1
    nb = sum(1 for v in PLACE.values() if v[4] == "B")
    print("placement: %d parts (%d on the back), halves %gx%g (logic) and %gx%g (power) mm, %d conflicts" % (len(comps), nb, W, HL, W, HP, problems))
    # ---- write the board
    tpl = (ROOT / "tools" / "templates" / "empty_4layer.kicad_pcb").read_text(encoding="utf-8")
    tpl = tpl.replace('(generator "pcbnew")', '(generator "openesc_tools")').replace('(paper "A4")', '(paper "A3")')
    tpl = re.sub(r'\(title_block.*?\n\t\)', '(title_block\n\t\t(title "OpenESC")\n\t\t(date "%s")\n\t\t(rev "%s")\n\t\t(company "Studio Sanka")\n\t\t(comment 1 "CERN-OHL-S-2.0")\n'
                 '\t\t(comment 2 "VINCENT")\n\t\t(comment 3 "ESC-PCB-%s")\n\t\t(comment 4 "Draft placement. No routing.")\n\t)' % (DATE, REV, REV), tpl, flags=re.S)
    netlines = "".join('\t(net %d "%s")\n' % (c, n) for n, c in sorted(codes.items(), key=lambda kv: kv[1]))
    body = "\n".join(outline()) + "\n" + "\n".join("\t" + sexpr.dump(build_fp(r, comps[r], fps[r], pinnet, codes), 1) for r in sorted(comps, key=lambda r: (re.match(r"[A-Z]+", r).group(), int(re.search(r"\d+", r).group())))) + "\n"
    tpl = tpl.replace('\t(net 0 "")\n', '\t(net 0 "")\n' + netlines)
    tpl = tpl.replace("\t(embedded_fonts no)\n)", body + "\t(embedded_fonts no)\n)")
    pcb_path.write_text(tpl, encoding="utf-8")
    print("wrote", pcb_path.relative_to(ROOT))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
