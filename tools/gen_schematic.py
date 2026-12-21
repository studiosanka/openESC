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
REV = "v0.6"
DATE = "21 DEC 2026"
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

    def place(self, libsym, ref, value, x, y, nets, fp=None, props=None, dnp=False, rot=0, tleft=False, toff=None, hidev=False, hider=False):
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
        if wide and toff:
            rx, ry, rj, vx, vy, vj = x + toff[0], y + toff[1], "left", x + toff[0], y + toff[1] + 2.0, "left"
        elif wide:
            rx, ry, rj, vx, vy, vj = x, y - ymax - 3.5, "center", x, y - ymin + 3.5, "center"
        elif toff:
            rx, ry, rj, vx, vy, vj = x + toff[0], y + toff[1], "left", x + toff[0], y + toff[1] + 2.0, "left"
        elif tleft:
            rx, ry, rj, vx, vy, vj = x - 3.0, y - 1.5, "right", x - 3.0, y + 1.5, "right"
        else:
            rx, ry, rj, vx, vy, vj = x + 3.0, y - 1.5, "left", x + 3.0, y + 1.5, "left"
        if rot == 180 and not wide:     # KiCad mirrors field offsets of a symbol rotated 180: pre-mirror them
            swap = {"left": "right", "right": "left", "center": "center"}
            rx, vx = 2 * x - rx, 2 * x - vx
        hide = "(hide yes) " if "#" in ref else ""
        vhide = "(hide yes) " if ("#" in ref or hidev) else ""
        hide = "(hide yes) " if ("#" in ref or hider) else ""
        lines.append("(property \"Reference\" %s (at %s %s 0) %s(effects (font (size 1.27 1.27))%s))" % (q(ref), f(rx), f(ry), hide, J(rj)))
        lines.append("(property \"Value\" %s (at %s %s 0) %s(effects (font (size 1.27 1.27))%s))" % (q(value), f(vx), f(vy), vhide, J(vj)))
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


MCU_NETS = {   # ATmega328P-PU, DIP-28 (docs/PIN_ASSIGNMENT.md)
    "1": "RESET", "2": "NC", "3": "TLM", "4": "SIG_MCU", "5": "CL_IN", "6": "SD_MCU", "7": "+5V", "8": "GND",
    "9": "XTAL1", "10": "XTAL2", "11": "AL_IN", "12": "AH_IN", "13": "TRIP", "14": "NC", "15": "BH_IN",
    "16": "BL_IN", "17": "CH_IN", "18": "MISO", "19": "SCK", "20": "AVCC", "21": "AREF", "22": "GND",
    "23": "BEMF_A", "24": "BEMF_B", "25": "BEMF_C", "26": "OA_OUT", "27": "NC", "28": "NC",
}
GATE = {1: "GND", 2: "LO_A", 3: "PHASE_A", 4: "HO_A", 5: "GND", 6: "LO_B", 7: "PHASE_B", 8: "HO_B", 9: "GND",
        10: "LO_C", 11: "PHASE_C", 12: "HO_C"}
SENSE = {1: "VBAT", 2: "VBAT", 3: "GND", 4: "GND", 5: "BEMF_A", 6: "BEMF_B", 7: "BEMF_C", 8: "NC", 9: "GND",
         10: "ISENSE_P", 11: "ISENSE_N", 12: "NC"}
R10, R10K, R1K = "MF1-4W-10R", "MFR-25FTE52-10K", "MFR0W4F1001A50"
CEL, C100N, CBULK, C22P = "50YXF10MEFC5X11", "178MU0013", "EKY-500ETD471MJ30S", "CC1H220KA1EDCH4B1100"
FET = "IRFB4110PBF"
OPT = {"Build": "50A"}      # parts fitted only in the 50 A build (shown DNP in the 30 A build)


def build_main():
    s = Sheet("OpenESC")
    P, T = s.place, s.text
    T("OPENESC  3S-6S / 30 A (50 A OPTION) THROUGH-HOLE BLDC ESC  -  DESIGN B: ATMEGA328P", 24, 20, 3.0, True)

    # ================================================================== POWER STAGE (12 FET footprints)
    T("3.1-3.2  Half-bridges (30 A: Q101-Q106; 50 A option: + Q107-Q112, DNP at 30 A), gate networks, back-EMF dividers (1/11)", 24, 28, 1.8, True)
    T("Q = IRFB4110PBF.  Gate network per FET: Rg 10R, turn-off diode UF4007, pull-down 10k (30 A FETs only).", 24, 90, 1.27)
    T("BEMF divider 10k over 1k.  Q107-Q112 networks (R130-R135, D110-D115) repeat Q101-Q106.  Bootstrap: C201-C203 10uF/50V, D201-D203 UF4007.", 24, 94, 1.27)
    for i, ph in enumerate("ABC"):
        xc = 58.42 + 99.06 * i
        yh, yl = 45.72, 66.04
        for n in (0, 1):
            xq = xc + 50.8 * n
            qh, ql = "Q%d" % (101 + 2 * i + 6 * n), "Q%d" % (102 + 2 * i + 6 * n)
            props, dnp = (OPT, True) if n else (None, False)
            if n == 0:
                P(FET, qh, FET, xq, yh, {"G": None, "D": "VBAT", "S": None}, hidev=True, toff=(3.5, -6.35))
                P(FET, ql, FET, xq, yl, {"G": None, "D": None, "S": "PGND"}, hidev=True, toff=(3.5, 2.5))
                sx, shy = s.pin(qh, "S")
                _, dly = s.pin(ql, "D")
                s.wire((sx, shy), (sx, dly))                     # PHASE node: hi source -> lo drain
                s.label("PHASE_" + ph, sx, shy + 5.08, 180)
                yj = shy + 2.54
                xb = sx + 10.16
                P(R10K, "R%d" % (113 + 2 * i), "10k", xb, yj + 3.81, {"1": None, "2": None}, tleft=True, hidev=True)
                P(R1K, "R%d" % (114 + 2 * i), "1k", xb, yj + 11.43, {"1": None, "2": "GND"}, tleft=True, hidev=True)
                s.wire((sx, yj), (xb, yj))
                s.label("BEMF_" + ph, xb, yj + 7.62, 0)
                P("TestPoint", "TP%d" % (4 + i), "TP", sx + 5.08, yj - 1.27, {"1": None}, toff=(2.5, -3.0), hidev=True)
            else:
                P(FET, qh, FET, xq, yh, {"G": None, "D": "VBAT", "S": None}, props=props, dnp=dnp, hidev=True, toff=(3.5, -6.35))
                P(FET, ql, FET, xq, yl, {"G": None, "D": None, "S": "PGND"}, props=props, dnp=dnp, hidev=True, toff=(3.5, 2.5))
                sx, shy = s.pin(qh, "S")
                _, dly = s.pin(ql, "D")
                s.wire((sx, shy), (sx, dly))
                s.label("PHASE_" + ph, sx, shy + 5.08, 180)
            for hi in (True, False):
                q_ = qh if hi else ql
                gx, gy = s.pin(q_, "G")
                if n == 0:
                    rg, dd, rp = (101 + 2 * i, 101 + 2 * i, 107 + 2 * i) if hi else (102 + 2 * i, 102 + 2 * i, 108 + 2 * i)
                else:
                    rg, dd, rp = (130 + 2 * i, 110 + 2 * i, None) if hi else (131 + 2 * i, 111 + 2 * i, None)
                xr, xd, xp = gx - 7.62, gx - 19.05, gx - 29.21
                P(R10, "R%d" % rg, "10R", xr, gy - 3.81, {"1": None, "2": None}, props=props, dnp=dnp, hidev=True)
                P("UF4007", "D%d" % dd, "UF4007", xd, gy - 3.81, {"A": None, "K": None}, rot=180, props=props, dnp=dnp, hidev=True, hider=bool(n))
                xl = xd
                if rp:
                    P(R10K, "R%d" % rp, "10k", xp, gy - 3.81, {"1": None, "2": ("PHASE_" + ph) if hi else "PGND"}, rot=180, hidev=True)
                    xl = xp
                s.wire((xl, gy), (gx, gy))                   # gate rail: [Rpd], D anode, Rg, FET gate
                ytop = gy - 7.62
                s.wire((xd, ytop), (xr, ytop))               # driver rail: D cathode, Rg
                xm = gx - 13.97
                s.wire((xm, ytop), (xm, ytop - 3.81))
                s.label(("HO_" if hi else "LO_") + ph, xm, ytop - 3.81, 90)
                s.label("G_%s%s%s" % (ph, "H" if hi else "L", "2" if n else ""), xl, gy, 180)

    # ================================================================== DC BUS, TAB BOLTS, SHUNT, PADS
    T("3.3  DC bus. PGND and GND join only through RS101 (Kelvin taps via net ties)", 24, 100, 1.8, True)
    yv, yc, yp = 106.68, 119.38, 132.08
    xs = [27.94 + 15.24 * k for k in range(5)]
    for k, x in enumerate(xs):
        ref = "C10%d" % (k + 1)
        if k < 2:
            P(CBULK, ref, "470uF/50V", x, yc, {"1": None, "2": None})
        else:
            P(CEL, ref, "10uF/50V", x, yc, {"1": None, "2": None})
        s.wire((x, yv), s.pin(ref, "1"))
        s.wire(s.pin(ref, "2"), (x, yp))
    xd7 = xs[-1] + 22.86
    P("P6KE33A", "D107", "P6KE33A", xd7, yc, {"A": "GND", "K": None}, rot=180, toff=(-12.0, -1.5))
    s.wire((xd7, yv), s.pin("D107", "K"))
    s.wire((xs[0], yv), (xd7, yv))
    s.wire((xs[0], yp), (xs[-1], yp))
    s.label("VBAT", xs[0], yv, 180)
    s.label("PGND", xs[0], yp, 180)
    P("PWR_FLAG", "#FLG101", "PWR_FLAG", xs[0] + 7.62, yv, {"1": None})
    P("PWR_FLAG", "#FLG102", "PWR_FLAG", xs[0] + 7.62, yp, {"1": None})
    ax, ay = s.pin("D107", "A")
    P("PWR_FLAG", "#FLG103", "PWR_FLAG", ax, ay, {"1": None})
    T("3.6  FET tab bolts (3.2 mm PTH tied to the tab net; Q107-Q112 = 50 A option)", 124, 104, 1.5)
    for k in range(12):
        n = 101 + k
        hi = (k % 6) % 2 == 0
        ph = "ABC"[(k % 6) // 2]
        opt = k >= 6
        P("MountingHole_Pad", "H%d" % n, "Q%d" % n, 126.0 + 14.0 * k, 114.3, {"1": "VBAT" if hi else "PHASE_" + ph},
          props=OPT if opt else None, dnp=opt)
    P("SBH-M-R001F", "RS101", "1mR 3W", 331.0, 92.71, {"1": "PGND", "3": "PGND", "2": "GND", "4": "GND"})
    P("NetTie_2", "NT101", "NetTie", 361.0, 90.17, {"A": "PGND", "B": "ISENSE_P"}, toff=(-2.5, -5.5))
    P("NetTie_2", "NT102", "NetTie", 361.0, 100.33, {"A": "GND", "B": "ISENSE_N"}, toff=(-2.5, -5.5))
    for k, (ref, val, net) in enumerate((("P101", "BAT+", "VBAT"), ("P102", "BAT-", "GND"), ("P103", "MOT A", "PHASE_A"))):
        P("WirePad", ref, val, 318.0 + 24.0 * k, 116.84, {"1": net})
    for k, (ref, val, net) in enumerate((("P104", "MOT B", "PHASE_B"), ("P105", "MOT C", "PHASE_C"))):
        P("WirePad", ref, val, 318.0 + 24.0 * k, 128.27, {"1": net})
    T("Shunt, Kelvin taps, pads", 312, 80, 1.5)

    # ================================================================== STACK-BUILD HEADERS
    T("5  Stack-build headers (Build=Stack)", 318, 28, 1.8, True)
    for ref, val, nets, x, y in (("J101", "Gate (male)", GATE, 330.2, 52.07), ("J201", "Gate (female)", GATE, 354.33, 52.07),
                                 ("J102", "Sense (male)", SENSE, 378.46, 52.07), ("J202", "Sense (female)", SENSE, 402.59, 52.07)):
        P("Conn_01x12", ref, val, x, y, {str(i): n for i, n in nets.items()},
          fp=("Connector_PinSocket_2.54mm:PinSocket_1x12_P2.54mm_Vertical" if ref in ("J201", "J202") else None), props={"Build": "Stack"})

    # ================================================================== MCU
    T("4.1  MCU ATmega328P-PU, 16 MHz crystal, ICSP (pin map: docs/PIN_ASSIGNMENT.md)", 24, 142, 1.8, True)
    mx, my = 63.5, 177.8
    P("ATMEGA328P-PU", "U201", "ATmega328P-PU", mx, my, dict(MCU_NETS, **{"1": None}))   # pin 1 is wired to R201 and labelled below
    p1x, p1y = s.pin("U201", "1")
    xr = p1x - 5.08
    P(R10K, "R201", "10k", xr, p1y - 3.81, {"1": None, "2": "+5V"}, rot=180)
    s.wire((p1x, p1y), (xr, p1y))
    s.label("RESET", xr, p1y, 180)
    # crystal block (wired): XTAL1 - Y201 - XTAL2, load caps to GND
    yx, yy = 40.64, 215.9
    P("H1OEL89CSC-SUGYLC-16M", "Y201", "16MHz", yx, yy, {"1": None, "2": None}, tleft=False, toff=(-2.5, -6.5))
    P(C22P, "C220", "22pF", yx - 10.16, yy + 3.81, {"1": None, "2": "GND"})
    P(C22P, "C221", "22pF", yx + 10.16, yy + 3.81, {"1": None, "2": "GND"})
    s.wire(s.pin("Y201", "1"), (yx - 10.16, yy))
    s.wire(s.pin("Y201", "2"), (yx + 10.16, yy))
    s.label("XTAL1", yx - 10.16, yy, 180)
    s.label("XTAL2", yx + 10.16, yy, 0)
    # MCU decoupling: VCC and AVCC caps wired to a +5V rail / GND rail, AREF cap
    cyy = 218.44
    P(C100N, "C217", "100nF/50V", 76.2, cyy, {"1": "+5V", "2": "GND"})           # VCC
    P(R10, "R218", "10R", 88.9, cyy, {"1": "+5V", "2": "AVCC"})                  # AVCC low-pass filter (datasheet 1.1.7)
    P(C100N, "C218", "100nF/50V", 101.6, cyy, {"1": "AVCC", "2": "GND"})
    P(C100N, "C219", "100nF/50V", 114.3, cyy, {"1": "AREF", "2": "GND"})
    fx, fy = s.pin("C218", "1")
    P("PWR_FLAG", "#FLG104", "PWR_FLAG", fx, fy, {"1": None})   # AVCC is fed through R218, a passive
    # signal input chain
    P(R1K, "R208", "1k", 129.54, 205.74, {"1": "SIG_IN", "2": None})
    P(R10K, "R209", "10k", 129.54, 213.36, {"1": None, "2": "GND"})
    s.label("SIG_MCU", 129.54, 209.55, 0)
    P("WirePad", "P201", "SIG", 24.13, 233.68, {"1": "SIG_IN"})
    P("WirePad", "P202", "GND", 49.53, 233.68, {"1": "GND"})
    P("WirePad", "P203", "TLM", 74.93, 233.68, {"1": "TLM"})
    # ICSP (1x6): MISO, +5V, SCK, MOSI(=CH_IN), RESET, GND
    P("Conn_01x06", "J203", "ICSP (1x6)", 392.43, 162.56,
      {"1": "MISO", "2": "+5V", "3": "SCK", "4": "CH_IN", "5": "RESET", "6": "GND"})
    T("J203: 1 MISO, 2 +5V, 3 SCK, 4 MOSI (= CH_IN), 5 RESET, 6 GND", 340, 148, 1.3)

    # ================================================================== GATE DRIVERS
    T("4.2-4.3  IR2110 drivers (logic VDD = 5 V), bootstrap, decoupling, HIN/LIN pull-downs", 132, 146, 1.8, True)
    for k, ph in enumerate("ABC"):
        cx, cy = 160.02 + 76.2 * k, 170.18
        u = "U%d" % (202 + k)
        P("IR2110PBF", u, "IR2110PBF", cx, cy, {"1": "LO_" + ph, "2": "GND", "3": "+12V", "5": None, "6": None, "7": "HO_" + ph,
                                                 "9": "+5V", "10": None, "11": "DRV_SD", "12": None, "13": "GND"})
        vsx, vsy = s.pin(u, "5")
        vbx, vby = s.pin(u, "6")
        xj = vsx - 8.89
        xc_ = xj - 10.16
        xd = xj - 5.08
        cb, db = "C%d" % (201 + k), "D%d" % (201 + k)
        P(CEL, cb, "10uF/50V", xc_, vsy + 3.81, {"1": None, "2": None}, rot=180, tleft=True, hidev=True)   # pin1 (VB) bottom, pin2 (VS) top
        P("UF4007", db, "UF4007", xd, vby + 8.89, {"A": "+12V", "K": None}, rot=180, hidev=True)
        s.wire((vsx, vsy), s.pin(cb, "2"))                                   # VS -> bootstrap cap top
        s.wire((vbx, vby), (xj, vby), (xj, vby + 5.08), s.pin(cb, "1"))      # VB -> cap bottom
        s.wire((xd, vby + 5.08), s.pin(db, "K"))
        s.label("PHASE_" + ph, xc_, vsy, 180)
        s.label("VB_" + ph, xc_ + 2.54, vby + 5.08, 270)
        # HIN / LIN with their pull-downs (wired)
        px, py = s.pin(u, "10")      # HIN: pull-down hangs below the wire
        P(R10K, "R%d" % (212 + 2 * k), "10k", px + 10.16, py + 3.81, {"1": None, "2": "GND"})
        s.wire((px, py), (px + 10.16, py))
        s.label(ph + "H_IN", px + 10.16, py, 0)
        px, py = s.pin(u, "12")      # LIN: pull-down stands above the wire
        P(R10K, "R%d" % (213 + 2 * k), "10k", px + 10.16, py - 3.81, {"1": None, "2": "GND"}, rot=180, toff=(-7.0, -1.5))
        s.wire((px, py), (px + 10.16, py))
        s.label(ph + "L_IN", px + 10.16, py, 0)
        # decoupling cluster below the IC
        yy = cy + 26.67
        c4, c7, c10 = cx - 15.24, cx, cx + 15.24
        P(CEL, "C%d" % (204 + k), "10uF/50V", c4, yy, {"1": None, "2": None})
        P(C100N, "C%d" % (207 + k), "100nF/50V", c7, yy, {"1": None, "2": None})
        P(C100N, "C%d" % (210 + k), "100nF/50V", c10, yy, {"1": "+5V", "2": None})
        t_, b_ = s.pin("C%d" % (204 + k), "1")[1], s.pin("C%d" % (204 + k), "2")[1]
        s.wire((c4, t_), (c7, t_))
        s.wire((c4, b_), (c10, b_))
        s.label("+12V", c4, t_, 180)
        s.label("GND", c4, b_, 180)

    # ================================================================== SHUNT AMPLIFIER, HARDWARE OVERCURRENT TRIP, SD LOGIC
    T("4.5  Shunt amp, OC trip", 256, 208, 1.8, True)
    ux, uy = 308.61, 222.25
    P("LM358P", "U207", "LM358P", ux, uy, {"3": "ISNS_F", "2": "OA_FB", "5": "OA_OUT", "6": "TRIP_REF", "1": "OA_OUT", "7": "TRIP", "4": "GND", "8": "+5V"}, toff=(6.0, -12.0))
    for k, (lib, ref, val, n) in enumerate((
            (R1K, "R203", "1k", {"1": "ISENSE_P", "2": "ISNS_F"}), (C100N, "C222", "100nF/50V", {"1": "ISNS_F", "2": "ISENSE_N"}),
            (R10K, "R204", "10k", {"1": "OA_OUT", "2": "OA_FB"}), (R1K, "R205", "1k", {"1": "OA_FB", "2": "ISENSE_N"}),
            (R10K, "R206", "10k", {"1": "+5V", "2": "TRIP_REF"}), (R1K, "R207", "1k", {"1": "TRIP_REF", "2": "GND"}),
            (R1K, "R210", "1k", {"1": "+5V", "2": "TRIP"}), (C100N, "C223", "100nF/50V", {"1": "+5V", "2": "GND"}))):
        P(lib, ref, val, 332.74 + 9.52 * k, 226.06, n)
    P("UF4007", "D116", "UF4007", 349.25, 190.5, {"A": "TRIP", "K": "DRV_SD"})
    P("UF4007", "D117", "UF4007", 361.95, 190.5, {"A": "SD_MCU", "K": "DRV_SD"})
    P(R10K, "R202", "10k", 374.65, 190.5, {"1": "DRV_SD", "2": "GND"})
    P(R1K, "R211", "1k", 387.35, 190.5, {"1": "+5V", "2": "SD_MCU"})
    P("TestPoint", "TP9", "TP", 398.78, 190.5, {"1": "DRV_SD"}, toff=(2.5, -3.0))
    T("SD = SD_MCU or TRIP (diode-OR)", 340, 172, 1.3)

    # ================================================================== SUPPLIES
    T("4.4  Supplies: L7812CV (VBAT to +12V), L7805CV (+12V to +5V), tabs = GND", 142, 208, 1.8, True)
    ry = 223.52
    P("L7812CV", "U205", "L7812CV", 152.4, ry, {"IN": None, "OUT": None, "GND": "GND"})
    P("L7805CV", "U206", "L7805CV", 228.6, ry, {"IN": None, "OUT": None, "GND": "GND"})
    ix, iy = s.pin("U205", "IN")
    ox, oy = s.pin("U205", "OUT")
    P(CEL, "C213", "10uF/50V", ix - 10.16, iy + 3.81, {"1": None, "2": "GND"})
    s.wire(s.pin("C213", "1"), (ix, iy))
    s.label("VBAT", ix - 5.08, iy, 90)
    jx, jy = s.pin("U206", "IN")
    s.wire((ox, oy), (jx, jy))
    P(CEL, "C214", "10uF/50V", ox + 12.7, oy + 3.81, {"1": None, "2": "GND"})
    s.wire((ox + 12.7, oy), s.pin("C214", "1"))
    P("TestPoint", "TP1", "TP", ox + 27.94, oy - 1.27, {"1": None}, toff=(2.5, -3.0))
    s.label("+12V", ox + 38.1, oy, 90)
    qx, qy = s.pin("U206", "OUT")
    P(CEL, "C215", "10uF/50V", qx + 10.16, qy + 3.81, {"1": None, "2": "GND"})
    s.wire((qx, qy), s.pin("C215", "1"))
    s.label("+5V", qx + 5.08, qy, 90)
    P("TestPoint", "TP2", "TP", qx + 21.59, qy - 1.27, {"1": "+5V"}, toff=(2.5, -3.0))
    P("TestPoint", "TP3", "TP", qx + 31.75, qy - 1.27, {"1": "GND"}, toff=(2.5, -3.0))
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
    # Project and rules files are written once only: from v0.6 the board is laid out by hand in KiCad and the
    # project settings (design rules, net classes, colours) belong to the layout, so never overwrite them.
    if not (d / (name + ".kicad_pro")).exists():
        (d / (name + ".kicad_pro")).write_text(json.dumps(pro, indent=2) + "\n", encoding="utf-8")
    if not (d / (name + ".kicad_dru")).exists():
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
