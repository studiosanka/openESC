#!/usr/bin/env python3
"""Generate the OpenESC KiCad project (one design, card and stack builds) from the design spec.

    hardware/openesc/openesc.kicad_sch   ONE A3 sheet: power stage, DC bus, MCU, gate drivers, supplies, headers
                                         (headers J101/J102/J201/J202 carry Build=Stack: not fitted in the card build)

Passives are wired to their ICs where the circuit is local (gate networks, back-EMF dividers, bootstrap, DC bus,
regulator caps); everything else uses global net labels placed on the pin ends. The schematic is a netlist-accurate
capture of docs/ESC_Design_Spec.md (tools/check_netlist.py verifies it). No PCB routing is done here.
Uses the Studio Sanka drawing sheet (hardware/openesc/Studio Sanka KiCad Sheet.kicad_wks).

The generator is deterministic (uuid5), so re-running it produces stable diffs.
Run:  python tools/gen_schematic.py
"""
import json
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_library as BL  # noqa: E402
from kicadlib import f, q  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
HW = ROOT / "hardware"
NS = uuid.UUID("5a11c0de-0e5c-4e5c-9e5c-0000000000a1")
WKS = "Studio Sanka KiCad Sheet.kicad_wks"
REV = "v0.4"
DATE = "17 DEC 2026"
DRAWN = "VINCENT"

PROJECT = "openesc"
ROOT_UUID = "0e5c0000-0000-4000-8000-000000000e5c"
OUTDIR = HW / "openesc"
G = 1.27  # connection grid


def U(*key):
    return str(uuid.uuid5(NS, "/".join(str(k) for k in key)))


LABEL_ANGLE = {0: 180, 180: 0, 270: 90, 90: 270}
JUSTIFY = {0: "left", 90: "left", 180: "right", 270: "right"}
BL_CAT = {}


def J(just):
    """KiCad has no 'center' justify keyword: centred text simply omits (justify ...)."""
    return "" if just == "center" else " (justify %s)" % just


def snap(v):
    return round(round(v / G) * G, 4)


class Sheet:
    def __init__(self, title):
        self.key, self.title = "main", title
        self.body = []
        self.used = {}
        self.refs = {}
        self.pins = {}      # ref -> {pin number or name: (x, y)}
        self.segs = []      # wire segments
        self.pin_ends = []  # every symbol pin end (for junctions)

    def _inst(self, ref):
        return "(instances (project %s (path %s (reference %s) (unit 1))))" % (q(PROJECT), q("/" + ROOT_UUID), q(ref))

    def pin(self, ref, key):
        return self.pins[ref][key]

    def label(self, net, x, y, angle):
        self.body.append(
            "(global_label %s (shape bidirectional) (at %s %s %s) (fields_autoplaced yes) "
            "(effects (font (size 1.27 1.27)) (justify %s)) (uuid %s) "
            "(property \"Intersheet References\" \"${INTERSHEET_REFS}\" (at %s %s 0) (hide yes) (effects (font (size 1.27 1.27)))))"
            % (q(net), f(x), f(y), angle, JUSTIFY[angle], q(U(self.key, "lbl", net, x, y)), f(x), f(y)))

    def noconn(self, x, y):
        self.body.append("(no_connect (at %s %s) (uuid %s))" % (f(x), f(y), q(U(self.key, "nc", x, y))))

    def text(self, s, x, y, size=2.54, bold=False):
        self.body.append("(text %s (exclude_from_sim no) (at %s %s 0) (effects (font (size %s %s)%s) (justify left bottom)) (uuid %s))"
                         % (q(s), f(x), f(y), f(size), f(size), " bold" if bold else "", q(U(self.key, "txt", s, x, y))))

    def wire(self, *pts):
        for a, b in zip(pts, pts[1:]):
            a, b = (round(a[0], 3), round(a[1], 3)), (round(b[0], 3), round(b[1], 3))
            assert a[0] == b[0] or a[1] == b[1], "wire must be orthogonal: %s -> %s" % (a, b)
            if a != b:
                self.segs.append((a, b))

    def place(self, libsym, ref, value, x, y, nets, fp=None, props=None, dnp=False, rot=0, tleft=False, toff=None):
        """nets: pin number/name -> net name (global label on the pin end), "NC" (no-connect flag) or None (wired by the caller)."""
        lib, sym = BL.ALL_SYMS[libsym]
        self.used[libsym] = (lib, sym)
        x, y = snap(x), snap(y)
        assert ref not in self.refs, "duplicate ref " + ref
        self.refs[ref] = x
        pr = {"Reference": ref, "Value": value, "Footprint": fp or sym.footprint, "Datasheet": sym.datasheet,
              "Description": sym.desc}
        pr.update(sym.props)
        if props:
            pr.update(props)
        lines = ["(symbol (lib_id %s) (at %s %s %d) (unit 1) (exclude_from_sim no) (in_bom %s) (on_board %s) (dnp %s) (fields_autoplaced yes) (uuid %s)"
                 % (q(lib + ":" + libsym), f(x), f(y), rot, "yes" if sym.in_bom else "no", "yes" if sym.on_board else "no",
                    "yes" if dnp else "no", q(U(self.key, "sym", ref)))]
        wide = len(sym.pins) > 3 or libsym.startswith("Conn")
        ymax = max([p[4] for p in sym.pins] + [3.81])
        ymin = min([p[4] for p in sym.pins] + [-3.81])
        if wide:
            rx, ry, rj, vx, vy, vj = x, y - ymax - 3.5, "center", x, y - ymin + 3.5, "center"
        elif toff:
            rx, ry, rj, vx, vy, vj = x + toff[0], y + toff[1], "left", x + toff[0], y + toff[1] + 2.0, "left"
        elif tleft:
            rx, ry, rj, vx, vy, vj = x - 3.0, y - 1.5, "right", x - 3.0, y + 1.5, "right"
        else:
            rx, ry, rj, vx, vy, vj = x + 3.0, y - 1.5, "left", x + 3.0, y + 1.5, "left"
        hide = "(hide yes) " if "#" in ref else ""
        lines.append("(property \"Reference\" %s (at %s %s 0) %s(effects (font (size 1.27 1.27))%s))" % (q(ref), f(rx), f(ry), hide, J(rj)))
        lines.append("(property \"Value\" %s (at %s %s 0) %s(effects (font (size 1.27 1.27))%s))" % (q(value), f(vx), f(vy), hide, J(vj)))
        for k, v in pr.items():
            if k in ("Reference", "Value"):
                continue
            lines.append("(property %s %s (at %s %s 0) (hide yes) (effects (font (size 1.27 1.27))))" % (q(k), q(v), f(x), f(y)))
        for p in sym.pins:
            lines.append("(pin %s (uuid %s))" % (q(p[1]), q(U(self.key, "pin", ref, p[1]))))
        lines.append(self._inst(ref))
        lines.append(")")
        self.body.append(" ".join(lines))
        unknown = set(nets) - {p[1] for p in sym.pins} - {p[2] for p in sym.pins}
        assert not unknown, "%s: unknown pins %s" % (ref, unknown)
        self.pins[ref] = {}
        for typ, num, name, px, py, ang, ln, hidden in sym.pins:
            if typ == "no_connect":
                continue
            if rot == 180:
                px, py, ang = -px, -py, (ang + 180) % 360
            sx, sy = round(x + px, 3), round(y - py, 3)
            self.pins[ref][num] = self.pins[ref][name] = (sx, sy)
            self.pin_ends.append((sx, sy))
            if num in nets:
                net = nets[num]
            elif name in nets:
                net = nets[name]
            else:
                raise SystemExit("%s pin %s (%s) has no net" % (ref, num, name))
            if net is None:
                continue
            if net == "NC":
                self.noconn(sx, sy)
            else:
                self.label(net, sx, sy, LABEL_ANGLE[ang])

    def _wires(self):
        """Split wires at every point that lies on them, drop duplicates, add junctions where 3+ things meet."""
        segs = set()
        for a, b in self.segs:
            segs.add((a, b) if a <= b else (b, a))
        pts = set(self.pin_ends)
        for a, b in segs:
            pts.add(a)
            pts.add(b)
        out = set()
        for a, b in segs:
            inside = []
            for p in pts:
                if p in (a, b):
                    continue
                if a[0] == b[0] == p[0] and min(a[1], b[1]) < p[1] < max(a[1], b[1]):
                    inside.append(p)
                if a[1] == b[1] == p[1] and min(a[0], b[0]) < p[0] < max(a[0], b[0]):
                    inside.append(p)
            chain = sorted([a, b] + inside)
            for u, v in zip(chain, chain[1:]):
                out.add((u, v))
        deg = {}
        for a, b in out:
            deg[a] = deg.get(a, 0) + 1
            deg[b] = deg.get(b, 0) + 1
        for p in self.pin_ends:
            if p in deg:
                deg[p] += 1
        return sorted(out), sorted(p for p, d in deg.items() if d >= 3)

    def render(self):
        wires, junctions = self._wires()
        out = ["(kicad_sch", "\t(version 20260306)", '\t(generator "openesc_tools")', '\t(generator_version "1.0")',
               "\t(uuid %s)" % q(ROOT_UUID), '\t(paper "A3")',
               "\t(title_block (title %s) (date %s) (rev %s) (company \"Studio Sanka\") (comment 2 %s) (comment 3 %s))"
               % (q(self.title), q(DATE), q(REV), q(DRAWN), q("ESC-SCH-%s" % REV)), "\t(lib_symbols"]
        for name, (lib, sym) in sorted(self.used.items()):
            out.append("\t\t" + sym.render(prefix=lib + ":", indent="\t\t"))
        out.append("\t)")
        out.extend("\t" + b for b in self.body)
        for a, b in wires:
            out.append("\t(wire (pts (xy %s %s) (xy %s %s)) (stroke (width 0) (type default)) (uuid %s))"
                       % (f(a[0]), f(a[1]), f(b[0]), f(b[1]), q(U(self.key, "wire", a, b))))
        for p in junctions:
            out.append("\t(junction (at %s %s) (diameter 0) (color 0 0 0 0) (uuid %s))" % (f(p[0]), f(p[1]), q(U(self.key, "jn", p))))
        out.append('\t(sheet_instances (path "/" (page "1")))')
        out.append("\t(embedded_fonts no)")
        out.append(")")
        return "\n".join(out) + "\n"


MCU_NETS = {
    "1": None, "2": "OA_OUT", "3": "ISNS_F", "4": "OA_FB", "5": "BEMF_A", "6": "BEMF_B", "7": "BEMF_C",
    "8": "GND", "9": "DRV_SD", "10": "LED_DRV", "11": "SIG_MCU", "12": "TLM", "13": "+3V3", "14": "PGED",
    "15": "PGEC", "16": "NC", "17": "NC", "18": "NC", "19": "GND", "20": "VCAP", "21": "CH_IN", "22": "CL_IN",
    "23": "BH_IN", "24": "BL_IN", "25": "AH_IN", "26": "AL_IN", "27": "GND", "28": "+3V3",
}
GATE = {1: "GND", 2: "LO_A", 3: "PHASE_A", 4: "HO_A", 5: "GND", 6: "LO_B", 7: "PHASE_B", 8: "HO_B", 9: "GND",
        10: "LO_C", 11: "PHASE_C", 12: "HO_C"}
SENSE = {1: "VBAT", 2: "VBAT", 3: "GND", 4: "GND", 5: "BEMF_A", 6: "BEMF_B", 7: "BEMF_C", 8: "NC", 9: "GND",
         10: "ISENSE_P", 11: "ISENSE_N", 12: "NC"}
R10, R10K, R1K = "MFR0W4F100JA50", "MFR0W4F1002A50", "MFR0W4F1001A50"
C10U, C100N, C470 = "CD1H106KC9IER2F100", "C322C104K5R5TA7301", "EKY-500ETD471MJ30S"


def build_main():
    s = Sheet("OpenESC")
    P, T = s.place, s.text
    T("OPENESC  3S-6S / 30 A THROUGH-HOLE BLDC ESC  -  ONE DESIGN, TWO BUILDS (CARD / STACK)", 24, 20, 3.0, True)

    # ================================================================== POWER STAGE (spec 3.1, 3.2, 3.4, 3.6)
    T("3.1-3.2  Half-bridges, gate networks, back-EMF dividers (1/11)", 24, 28, 1.8, True)
    for i, ph in enumerate("ABC"):
        xc = 66.0 + 74.0 * i
        yh, yl = 45.72, 66.04
        qh, ql = "Q%d" % (101 + 2 * i), "Q%d" % (102 + 2 * i)
        P("IRFB3206PBF", qh, "IRFB3206PBF", xc, yh, {"G": None, "D": "VBAT", "S": None})
        P("IRFB3206PBF", ql, "IRFB3206PBF", xc, yl, {"G": None, "D": None, "S": "PGND"})
        sx, shy = s.pin(qh, "S")
        _, dly = s.pin(ql, "D")
        s.wire((sx, shy), (sx, dly))                     # PHASE node: hi source -> lo drain
        s.label("PHASE_" + ph, sx, shy + 5.08, 180)
        yj = shy + 2.54
        xb = sx + 10.16
        P(R10K, "R%d" % (113 + 2 * i), "10k", xb, yj + 3.81, {"1": None, "2": None}, tleft=True)
        P(R1K, "R%d" % (114 + 2 * i), "1k", xb, yj + 11.43, {"1": None, "2": "GND"}, tleft=True)
        s.wire((sx, yj), (xb, yj))
        s.label("BEMF_" + ph, xb, yj + 7.62, 0)
        P("TestPoint", "TP%d" % (4 + i), "TP", sx + 5.08, yj - 1.27, {"1": None}, toff=(2.5, -3.0))
        for hi in (True, False):
            q_ = qh if hi else ql
            gx, gy = s.pin(q_, "G")
            rg, dd, rp = (101 + 2 * i, 101 + 2 * i, 107 + 2 * i) if hi else (102 + 2 * i, 102 + 2 * i, 108 + 2 * i)
            xr, xd, xp = gx - 7.62, gx - 20.32, gx - 33.02
            P(R10, "R%d" % rg, "10R", xr, gy - 3.81, {"1": None, "2": None})
            P("UF4007", "D%d" % dd, "UF4007", xd, gy - 3.81, {"A": None, "K": None}, rot=180)
            P(R10K, "R%d" % rp, "10k", xp, gy - 3.81, {"1": None, "2": ("PHASE_" + ph) if hi else "PGND"}, rot=180)
            s.wire((xp, gy), (gx, gy))                   # gate rail: Rpd, D anode, Rg, FET gate
            ytop = gy - 7.62
            s.wire((xd, ytop), (xr, ytop))               # driver rail: D cathode, Rg
            xm = gx - 13.97
            s.wire((xm, ytop), (xm, ytop - 3.81))
            s.label(("HO_" if hi else "LO_") + ph, xm, ytop - 3.81, 90)
            s.label("G_%s%s" % (ph, "H" if hi else "L"), xp, gy, 180)
        P("WirePad", "P%d" % (103 + i), "MOT " + ph, xc + 10.16, 86.36, {"1": "PHASE_" + ph})
        for k, (rr, net) in enumerate(((101 + 2 * i, "VBAT"), (102 + 2 * i, "PHASE_" + ph))):
            P("MountingHole_Pad", "H%d" % rr, "tab Q%d" % rr, xc - 22.86 + 25.4 * k, 99.06, {"1": net})
    T("3.6  Motor pads, FET tab bolts (3.2 mm PTH tied to the tab net)", 24, 80, 1.8, True)

    # ================================================================== DC BUS, SHUNT, PROTECTION (spec 3.3)
    T("3.3  DC bus, shunt, protection. PGND and GND join only through RS101", 236, 28, 1.8, True)
    yv, yp, yc = 44.45, 69.85, 57.15
    xs = [251.46 + 15.24 * k for k in range(5)]
    for k, x in enumerate(xs):
        ref = "C10%d" % (k + 1)
        if k < 2:
            P(C470, ref, "470uF/50V", x, yc, {"1": None, "2": None})
        else:
            P(C10U, ref, "10uF/50V", x, yc, {"1": None, "2": None})
        s.wire((x, yv), s.pin(ref, "1"))
        s.wire(s.pin(ref, "2"), (x, yp))
    xd7 = xs[-1] + 15.24
    P("P6KE33A", "D107", "P6KE33A", xd7, yc, {"A": "GND", "K": None}, rot=180)
    s.wire((xd7, yv), s.pin("D107", "K"))
    s.wire((xs[0], yv), (xd7, yv))
    s.wire((xs[0], yp), (xs[-1], yp))
    s.label("VBAT", xs[0], yv, 180)
    s.label("PGND", xs[0], yp, 180)
    P("PWR_FLAG", "#FLG101", "PWR_FLAG", xs[0] + 7.62, yv, {"1": None})
    P("PWR_FLAG", "#FLG102", "PWR_FLAG", xs[0] + 7.62, yp, {"1": None})
    ax, ay = s.pin("D107", "A")
    P("PWR_FLAG", "#FLG103", "PWR_FLAG", ax, ay, {"1": None})
    P("SBH-M-R001F", "RS101", "1mR 3W", 274.32, 91.44, {"1": "PGND", "3": "PGND", "2": "GND", "4": "GND"})
    P("NetTie_2", "NT101", "NetTie", 317.5, 88.9, {"A": "PGND", "B": "ISENSE_P"}, toff=(-2.5, -5.5))
    P("NetTie_2", "NT102", "NetTie", 317.5, 101.6, {"A": "GND", "B": "ISENSE_N"}, toff=(-2.5, -5.5))
    T("Shunt and Kelvin taps (net ties)", 244, 80, 1.5)
    P("WirePad", "P101", "BAT+", 254.0, 116.84, {"1": "VBAT"})
    P("WirePad", "P102", "BAT-", 289.56, 116.84, {"1": "GND"})

    # ================================================================== STACK-BUILD HEADERS (spec 5)
    T("5  Stack-build headers (Build=Stack)", 340, 28, 1.8, True)
    for ref, val, nets, x, y in (("J101", "Gate (male)", GATE, 370.84, 48.26), ("J201", "Gate (female)", GATE, 396.24, 48.26),
                                 ("J102", "Sense (male)", SENSE, 370.84, 99.06), ("J202", "Sense (female)", SENSE, 396.24, 99.06)):
        P("Conn_01x12", ref, val, x, y, {str(i): n for i, n in nets.items()},
          fp=("Connector_PinSocket_2.54mm:PinSocket_1x12_P2.54mm_Vertical" if ref in ("J201", "J202") else None), props={"Build": "Stack"})

    # ================================================================== MCU (spec 4.1, 4.5, 4.6)
    T("4.1  MCU dsPIC33EP64MC202 and sensing (pin map: docs/PIN_ASSIGNMENT.md)", 24, 125, 1.8, True)
    mx, my = 88.9, 166.37
    nets = dict(MCU_NETS)
    P("dsPIC33EP64MC202-E_SP", "U201", "dsPIC33EP64MC202-E/SP", mx, my, nets)
    p1x, p1y = s.pin("U201", "1")
    xr = p1x - 7.62
    P(R10K, "R201", "10k", xr, p1y - 3.81, {"1": None, "2": "+3V3"}, rot=180)
    s.wire((p1x, p1y), (xr, p1y))
    s.label("MCLR", p1x - 3.81, p1y, 90)
    for k, (lib, ref, val, n) in enumerate((
            (R1K, "R203", "1k", {"1": "ISENSE_P", "2": "ISNS_F"}), (C100N, "C219", "100nF/50V", {"1": "ISNS_F", "2": "ISENSE_N"}),
            (R10K, "R204", "10k", {"1": "OA_OUT", "2": "OA_FB"}), (R1K, "R205", "1k", {"1": "OA_FB", "2": "ISENSE_N"}))):
        P(lib, ref, val, 306.0 + 12.7 * k, 203.0, n)
    T("OA2 current amplifier: R203/C219 filter, R204/R205 gain", 300, 186, 1.3)
    # LED and signal input chains (stacked, end-to-end)
    P(R1K, "R210", "1k", 33.02, 198.12, {"1": "LED_DRV", "2": None})
    P("XL-302SURD", "LED201", "RED 3mm", 33.02, 205.74, {"A": None, "K": "GND"})
    s.label("LED_A", 33.02, 201.93, 180)
    P(R1K, "R208", "1k", 58.42, 198.12, {"1": "SIG_IN", "2": None})
    P(R10K, "R209", "10k", 58.42, 205.74, {"1": None, "2": "GND"})
    s.label("SIG_MCU", 58.42, 201.93, 180)
    P("WirePad", "P201", "SIG", 36.83, 226.06, {"1": "SIG_IN"})
    P("WirePad", "P202", "GND", 62.23, 226.06, {"1": "GND"})
    P("WirePad", "P203", "TLM", 87.63, 226.06, {"1": "TLM"})
    # MCU decoupling: three caps wired to a +3V3 rail and a GND rail
    cyy = 205.74
    cxs = [101.6, 116.84, 132.08]
    for x, (lib, ref, val) in zip(cxs, ((C10U, "C215", "10uF/50V"), (C100N, "C217", "100nF/50V"), (C100N, "C218", "100nF/50V"))):
        P(lib, ref, val, x, cyy, {"1": None, "2": None})
    ty, by = s.pin("C215", "1")[1], s.pin("C215", "2")[1]
    s.wire((cxs[0], ty), (cxs[-1], ty))
    s.wire((cxs[0], by), (cxs[-1], by))
    s.label("+3V3", cxs[0], ty, 180)
    s.label("GND", cxs[0], by, 180)
    P(C10U, "C216", "10uF/50V", 134.62, 182.88, {"1": "VCAP", "2": "GND"})
    P("Conn_01x06", "J203", "ICSP (pads)", 372.11, 205.74, {"1": "MCLR", "2": "+3V3", "3": "GND", "4": "PGED", "5": "PGEC", "6": "NC"})
    T("J203: 1 MCLR, 2 +3V3, 3 GND, 4 PGED, 5 PGEC, 6 NC", 330, 190, 1.3)
    P("TestPoint", "TP7", "TP", 124.46, 140.97, {"1": "ISNS_F"}, toff=(2.5, -3.0))

    # ================================================================== GATE DRIVERS (spec 4.2, 4.3)
    T("4.2-4.3  IR2110 drivers, bootstrap, decoupling", 150, 117, 1.8, True)
    for k, ph in enumerate("ABC"):
        cx, cy = 165.1 + 88.9 * k, 139.7
        u = "U%d" % (202 + k)
        P("IR2110PBF", u, "IR2110PBF", cx, cy, {"1": "LO_" + ph, "2": "GND", "3": "+12V", "5": None, "6": None, "7": "HO_" + ph,
                                                 "9": "+3V3", "10": ph + "H_IN", "11": "DRV_SD", "12": ph + "L_IN", "13": "GND"})
        vsx, vsy = s.pin(u, "5")
        vbx, vby = s.pin(u, "6")
        xj = vsx - 8.89
        xc_ = xj - 10.16
        xd = xj - 5.08
        cb, db = "C%d" % (201 + k), "D%d" % (201 + k)
        P(C10U, cb, "10uF/50V", xc_, vsy + 3.81, {"1": None, "2": None}, rot=180, tleft=True)   # pin1 (VB) bottom, pin2 (VS) top
        P("UF4007", db, "UF4007", xd, vby + 8.89, {"A": "+12V", "K": None}, rot=180)
        s.wire((vsx, vsy), s.pin(cb, "2"))                                   # VS -> bootstrap cap top
        s.wire((vbx, vby), (xj, vby), (xj, vby + 5.08), s.pin(cb, "1"))      # VB -> cap bottom
        s.wire((xd, vby + 5.08), s.pin(db, "K"))
        s.label("PHASE_" + ph, xc_, vsy, 180)
        s.label("VB_" + ph, xc_ + 2.54, vby + 5.08, 270)
        # decoupling cluster below the IC
        yy = cy + 26.67
        c4, c7, c10 = cx - 12.7, cx - 2.54, cx + 10.16
        P(C10U, "C%d" % (204 + k), "10uF/50V", c4, yy, {"1": None, "2": None})
        P(C100N, "C%d" % (207 + k), "100nF/50V", c7, yy, {"1": None, "2": None})
        P(C100N, "C%d" % (210 + k), "100nF/50V", c10, yy, {"1": "+3V3", "2": None})
        t_, b_ = s.pin("C%d" % (204 + k), "1")[1], s.pin("C%d" % (204 + k), "2")[1]
        s.wire((c4, t_), (c7, t_))
        s.wire((c4, b_), (c10, b_))
        s.label("+12V", c4, t_, 180)
        s.label("GND", c4, b_, 180)
    P(R10K, "R202", "10k", 381.0, 139.7, {"1": "DRV_SD", "2": "+3V3"})
    P("TestPoint", "TP9", "TP", 391.16, 139.7, {"1": "DRV_SD"}, toff=(2.5, -3.0))
    T("R202: drivers disabled until the MCU pulls SD low", 366, 128, 1.3)

    # ================================================================== SUPPLIES (spec 4.4)
    T("4.4  Supplies. U205 tab = GND; U206 tab = +3V3 (own island, NOT GND). Different pinouts.", 150, 196, 1.8, True)
    ry = 214.63
    P("L7812CV", "U205", "L7812CV", 152.4, ry, {"IN": None, "OUT": None, "GND": "GND"})
    P("LD1117V33", "U206", "LD1117V33", 231.14, ry, {"IN": None, "OUT": "+3V3", "GND": "GND"})
    ix, iy = s.pin("U205", "IN")
    ox, oy = s.pin("U205", "OUT")
    P(C10U, "C213", "10uF/50V", ix - 10.16, iy + 3.81, {"1": None, "2": "GND"})
    s.wire(s.pin("C213", "1"), (ix, iy))
    s.label("VBAT", ix - 5.08, iy, 90)
    jx, jy = s.pin("U206", "IN")
    s.wire((ox, oy), (jx, jy))
    P(C10U, "C214", "10uF/50V", ox + 12.7, oy + 3.81, {"1": None, "2": "GND"})
    s.wire((ox + 12.7, oy), s.pin("C214", "1"))
    P("TestPoint", "TP1", "TP", ox + 27.94, oy - 1.27, {"1": None}, toff=(2.5, -3.0))
    s.label("+12V", ox + 40.64, oy, 90)
    s.pins["U206"]  # OUT carries the +3V3 label
    P("TestPoint", "TP2", "TP", 270.0, ry - 5.08, {"1": "+3V3"}, toff=(2.5, -3.0))
    P("TestPoint", "TP3", "TP", 285.0, ry - 5.08, {"1": "GND"}, toff=(2.5, -3.0))
    return s


def netclasses():
    base = {"bus_width": 12, "clearance": 0.2, "diff_pair_gap": 0.25, "diff_pair_via_gap": 0.25, "diff_pair_width": 0.2,
            "line_style": 0, "microvia_diameter": 0.3, "microvia_drill": 0.1, "pcb_color": "rgba(0, 0, 0, 0.000)",
            "priority": 2147483647, "schematic_color": "rgba(0, 0, 0, 0.000)", "track_width": 0.2, "tuning_profile": "",
            "via_diameter": 0.6, "via_drill": 0.3, "wire_width": 6}

    def nc(name, prio, **kw):
        d = dict(base)
        d.update(kw)
        d["name"], d["priority"] = name, prio
        return d
    classes = [nc("Default", 2147483647),
               nc("Power", 0, clearance=0.2, track_width=2.0),   # the 0.5 mm Power-Power rule lives in openesc.kicad_dru (netclass clearance would also hit pads next to non-Power pads)
               nc("Gate", 1, track_width=0.5),                    # spec 6.4.3
               nc("Sense", 2, track_width=0.25)]                  # spec 6.4.6
    pats = [{"netclass": "Power", "pattern": p} for p in ("VBAT", "PGND", "GND", "PHASE_*")]
    pats += [{"netclass": "Gate", "pattern": p} for p in ("G_*", "HO_*", "LO_*", "VB_*")]
    pats += [{"netclass": "Sense", "pattern": p} for p in ("BEMF_*", "ISENSE_*", "ISNS_F", "OA_*")]
    return classes, pats


def write_project():
    d = OUTDIR
    d.mkdir(parents=True, exist_ok=True)
    name = PROJECT
    (d / (name + ".kicad_sch")).write_text(build_main().render(), encoding="utf-8")
    lib = "${KIPRJMOD}/../lib/"
    (d / "sym-lib-table").write_text(
        "(sym_lib_table\n  (version 7)\n"
        '  (lib (name "OpenESC_LCSC")(type "KiCad")(uri "%sOpenESC_LCSC.kicad_sym")(options "")(descr "OpenESC parts generated from LCSC/JLCPCB API data"))\n'
        '  (lib (name "OpenESC_Misc")(type "KiCad")(uri "%sOpenESC_Misc.kicad_sym")(options "")(descr "OpenESC generic symbols"))\n)\n' % (lib, lib), encoding="utf-8")
    (d / "fp-lib-table").write_text(
        "(fp_lib_table\n  (version 7)\n"
        '  (lib (name "OpenESC")(type "KiCad")(uri "%sOpenESC.pretty")(options "")(descr "OpenESC footprints (LCSC-converted + datasheet-derived)"))\n)\n' % lib, encoding="utf-8")
    classes, pats = netclasses()
    pro = json.loads((ROOT / "tools" / "templates" / "project.kicad_pro.json").read_text(encoding="utf-8"))
    pro["meta"]["filename"] = name + ".kicad_pro"
    pro["net_settings"]["classes"] = classes
    pro["net_settings"]["netclass_patterns"] = pats
    pro["text_variables"] = {"REV": REV}
    pro["sheets"] = [[ROOT_UUID, "Root"]]
    wks = WKS
    pro["schematic"]["page_layout_descr_file"] = wks
    pro["pcbnew"]["page_layout_descr_file"] = wks
    # draft placement: library-copy and silkscreen checks are noise until layout is finished
    rs = pro.setdefault("board", {}).setdefault("design_settings", {}).setdefault("rule_severities", {})
    for k in ("lib_footprint_issues", "lib_footprint_mismatch", "silk_overlap", "silk_over_copper", "silk_edge_clearance", "pth_inside_courtyard"):
        rs[k] = "ignore"
    (d / (name + ".kicad_pro")).write_text(json.dumps(pro, indent=2) + "\n", encoding="utf-8")
    (d / (name + ".kicad_dru")).write_text((ROOT / "tools" / "templates" / "openesc.kicad_dru").read_text(encoding="utf-8"), encoding="utf-8")


def main():
    BL.main()
    import gen_3d
    gen_3d.main()
    BL_CAT.update(json.loads((HW / "lib" / "parts.json").read_text(encoding="utf-8")))
    OUTDIR.mkdir(parents=True, exist_ok=True)
    write_project()
    print("generated: hardware/openesc/openesc.kicad_sch (one A3 sheet)")


if __name__ == "__main__":
    main()
