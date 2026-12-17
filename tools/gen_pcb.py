#!/usr/bin/env python3
"""Draft the OpenESC PCB: panel outline + part placement (no routing).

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
W, H, GAP = 60.0, 100.0, 5.0          # half size and snap gap
OX, OY = 100.0, 100.0                 # panel origin on the sheet
LOGIC_Y, POWER_Y = 0.0, H + GAP       # panel y of each half's top edge
TABS = (12.0, 30.0, 48.0)             # mouse-bite tab centres (x), 5 mm wide
TAB_W = 5.0
REV, DATE = "v0.3", "17 DEC 2026"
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
                          path=sexpr.first(sp, "tstamps")[1] + sexpr.first(c, "tstamps")[1],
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


# ------------------------------------------------------------------------------------------------ placement tables
PLACE = {}   # ref -> (half, x, y, rot, side)


def put(ref, half, x, y, rot=0, side="F"):
    assert ref not in PLACE, "placed twice: " + ref
    PLACE[ref] = (half, x, y, rot, side)


class Shelf:
    """Pack parts left to right in rows inside a rectangle of a half; rows grow downward."""

    def __init__(self, half, x0, y0, x1, y1, gap=0.4):
        self.half, self.x0, self.y0, self.x1, self.y1, self.gap = half, x0, y0, x1, y1, gap
        self.cx, self.cy, self.rowh = x0, y0, 0.0

    def add(self, ref, rot=0, bbs=None):
        bb = rbox(bbs[ref], rot)
        w, h = bb[2] - bb[0], bb[3] - bb[1]
        if self.cx + w > self.x1 + 1e-6:
            self.cx, self.cy, self.rowh = self.x0, self.cy + self.rowh + self.gap, 0.0
        if self.cy + h > self.y1 + 1e-6:
            raise SystemExit("shelf overflow at %s (%s %.0f..%.0f x %.0f..%.0f)" % (ref, self.half, self.x0, self.x1, self.y0, self.y1))
        put(ref, self.half, self.cx - bb[0], self.cy - bb[1], rot)
        self.cx += w + self.gap
        self.rowh = max(self.rowh, h)


def plan(bbs):
    # ---- common: mounting holes at the corners of both halves (same positions after the 180 deg stack turn)
    corners = [(3.5, 3.5), (W - 3.5, 3.5), (3.5, H - 3.5), (W - 3.5, H - 3.5)]
    for r, (x, y) in zip(("H107", "H108", "H109", "H110"), corners):
        put(r, "power", x, y)
    for r, (x, y) in zip(("H201", "H202", "H203", "H204"), corners):
        put(r, "logic", x, y)
    # ---- power half: header J101 (gate) at the snap edge, J102 (sense/power) at the far edge
    j101 = (16.0, 3.0)
    j102 = (17.0, H - 3.5)
    put("J101", "power", j101[0], j101[1], 90)
    put("J102", "power", j102[0], j102[1], 90)
    # ---- power half: three phase rows, hi FET (tab left) | gate parts | lo FET (tab right)
    for i, yc in enumerate((14.8, 28.4, 42.0)):
        qh, ql, hh, hl = "Q%d" % (101 + 2 * i), "Q%d" % (102 + 2 * i), "H%d" % (101 + 2 * i), "H%d" % (102 + 2 * i)
        put(qh, "power", 20.0, yc + 2.54, 90)
        put(hh, "power", 20.0 - 16.66, yc)
        put(ql, "power", 40.0, yc - 2.54, 270)
        put(hl, "power", 40.0 + 16.66, yc)
        for ref, x, dy in (("R%d" % (101 + 2 * i), 22.4, 5.25), ("D%d" % (101 + 2 * i), 25.2, 4.35), ("R%d" % (107 + 2 * i), 28.4, 5.25),
                           ("R%d" % (108 + 2 * i), 31.6, 5.25), ("D%d" % (102 + 2 * i), 34.85, 4.35), ("R%d" % (102 + 2 * i), 37.6, 5.25)):
            put(ref, "power", x, yc - dy, 270)
    # ---- power half: bottom strip
    put("C101", "power", 4.0, 57.5)
    put("C102", "power", 15.0, 57.5)
    put("RS101", "power", 26.0, 51.5)
    put("D107", "power", 38.5, 51.5)
    s = Shelf("power", 24.0, 56.8, 59.5, 62.8)
    for r in ("C103", "C104", "C105"):
        s.add(r, 0, bbs)
    for k, r in enumerate(("R113", "R115", "R117")):
        put(r, "power", 2.5 + 13.0 * k, 64.5)
    for k, r in enumerate(("R114", "R116", "R118")):
        put(r, "power", 2.5 + 13.0 * k, 68.0)
    s = Shelf("power", 42.0, 63.0, 59.5, 68.0)
    for r in ("TP4", "TP5", "TP6", "NT101", "NT102"):
        s.add(r, 0, bbs)
    for k, r in enumerate(("P101", "P102")):
        put(r, "power", 6.0 + 6.2 * k, 72.5)
    for k, r in enumerate(("P103", "P104", "P105")):
        put(r, "power", 47.0 + 6.2 * k - 6.2, 72.5)
    # ---- logic half (mirror of the power half's header positions: point reflection about the half centre)
    put("J201", "logic", W - j101[0], H - j101[1], 270, "B")
    put("J202", "logic", W - j102[0], H - j102[1], 270, "B")
    put("U201", "logic", 13.0, 17.0)
    s = Shelf("logic", 1.0, 19.5, 37.5, 42.0)
    for r in ("C210", "C211", "C212", "C217", "C218", "C216", "C215", "C219", "C213", "C214"):
        s.add(r, 0, bbs)
    s = Shelf("logic", 1.0, 43.5, 59.0, 53.0)
    for r in ("R201", "R202", "R203", "R204", "R205", "R208", "R209", "R210"):
        s.add(r, 0, bbs)
    put("U205", "logic", 38.0, 33.0 - 2.54, 270 - 180)  # placeholder, replaced below
    PLACE.pop("U205")
    put("U205", "logic", 58.0, 28.0, 90)
    put("U206", "logic", 58.0, 39.0, 90)
    # drivers: stacked column on the left, supporting parts to their right
    for k, u in enumerate(("U202", "U203", "U204")):
        y = 72.2 + 10.0 * k
        put(u, "logic", 9.8, y)
        sh = Shelf("logic", 32.0, y - 8.6, 59.0, y + 1.0, 0.3)
        for r in ("C%d" % (201 + k), "C%d" % (204 + k), "C%d" % (207 + k), "D%d" % (201 + k)):
            sh.add(r, 0, bbs)
    put("J203", "logic", 50.0, 3.0)
    s = Shelf("logic", 1.0, 54.0, 59.5, 64.0)
    for r in ("LED201", "P201", "P202", "P203", "TP1", "TP2", "TP3", "TP7", "TP9"):
        s.add(r, 0, bbs)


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
    node = head + out + tail
    return flip_layers(node) if side == "B" else node


def outline():
    ex = []
    n = 0

    def line(a, b, layer="Edge.Cuts", w=0.05):
        nonlocal n
        n += 1
        return '\t(gr_line (start %.3f %.3f) (end %.3f %.3f) (stroke (width %s) (type default)) (layer "%s") (uuid "%s"))' % (
            OX + a[0], OY + a[1], OX + b[0], OY + b[1], w, layer, U("edge", n))
    y1, y2, tot = H, H + GAP, 2 * H + GAP
    xs = [0.0]
    for c in TABS:
        xs += [c - TAB_W / 2, c + TAB_W / 2]
    xs.append(W)
    pts = [(0, 0), (W, 0), (W, y1), (W, y1)]
    # outer outline, clockwise from the logic half top-left
    seq = [(0, 0), (W, 0), (W, y1)]
    # right notch (between last tab and the right edge)
    seq += [(xs[-2], y1), (xs[-2], y2), (W, y2), (W, tot), (0, tot), (0, y2), (xs[1], y2), (xs[1], y1), (0, y1)]
    for a, b in zip(seq, seq[1:] + seq[:1]):
        if a != b:
            ex.append(line(a, b))
    # closed slots between tabs
    for k in range(len(TABS) - 1):
        a, b = TABS[k] + TAB_W / 2, TABS[k + 1] - TAB_W / 2
        r = [(a, y1), (b, y1), (b, y2), (a, y2)]
        for p, q2 in zip(r, r[1:] + r[:1]):
            ex.append(line(p, q2))
    # snap-line marker and half labels on User.Drawings
    ex.append(line((-2, y1 + GAP / 2), (W + 2, y1 + GAP / 2), "Dwgs.User", 0.1))
    holes = []
    for c in TABS:
        for k in range(5):
            holes.append('\t(footprint "MountingHole:MountingHole_0.5mm_Bite" (layer "F.Cu") (uuid "%s") (at %.3f %.3f) '
                         '(attr exclude_from_pos_files exclude_from_bom board_only) '
                         '(pad "" np_thru_hole circle (at 0 0) (size 0.5 0.5) (drill 0.5) (layers "*.Cu" "*.Mask") (uuid "%s")))'
                         % (U("bite", c, k), OX + c - 1.6 + 0.8 * k, OY + y1 + 0.25, U("bitepad", c, k)))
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
    plan(bbs)
    missing = set(comps) - set(PLACE)
    extra = set(PLACE) - set(comps)
    if missing or extra:
        sys.exit("placement mismatch: unplaced %s, unknown %s" % (sorted(missing), sorted(extra)))
    # ---- own checks: inside the half, courtyard overlaps
    rects = {}
    for ref in comps:
        half, x, y, rot, side = PLACE[ref]
        bb = rbox(bbs[ref], rot)
        rects[ref] = (half, x + bb[0], y + bb[1], x + bb[2], y + bb[3])
    problems = 0
    for ref, (half, x0, y0, x1, y1) in sorted(rects.items()):
        if x0 < 0.25 or y0 < 0.25 or x1 > W - 0.25 or y1 > H - 0.25:
            print("  outside half: %-5s %s x %.1f..%.1f y %.1f..%.1f" % (ref, half, x0, x1, y0, y1))
            problems += 1
    refs = sorted(rects)
    tabpair = {"H%d" % (101 + i): "Q%d" % (101 + i) for i in range(6)}
    for i, a in enumerate(refs):
        for b in refs[i + 1:]:
            ra, rb = rects[a], rects[b]
            if ra[0] != rb[0] or tabpair.get(a) == b or tabpair.get(b) == a:
                continue
            if min(ra[3], rb[3]) - max(ra[1], rb[1]) > 0.01 and min(ra[4], rb[4]) - max(ra[2], rb[2]) > 0.01:
                print("  overlap: %-5s %-5s" % (a, b))
                problems += 1
    print("placement: %d parts, %d courtyard/edge problems" % (len(comps), problems))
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
