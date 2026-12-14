#!/usr/bin/env python3
"""Generate the OpenESC KiCad projects (Variant A "Card" and Variant B "Stack") from the design spec.

    hardware/common/*.kicad_sch   sheets shared by both variants (power 1xx, logic 2xx)
    hardware/card/                Variant A project (interface sheet = pass-through note)
    hardware/stack/               Variant B project (interface sheet = J101/J102/J201/J202)

All connectivity is expressed with global net labels placed on the pin ends (no wires), so the
schematic is a netlist-accurate capture of docs/ESC_Design_Spec.md. No PCB routing is done.
Every sheet is A3 and uses the Studio Sanka drawing sheet (hardware/common/Studio Sanka KiCad Sheet.kicad_wks).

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
REV = "v0.2"
DATE = "14 DEC 2026"
DRAWN = "VINCENT"

PROJECTS = {"card": "openesc-card", "stack": "openesc-stack"}
ROOT_UUID = {"card": "c0a4d000-0000-4000-8000-00000000ca4d", "stack": "57ac4000-0000-4000-8000-000000057ac4"}
# key -> (uuid, sheet name, file, page, document-number code)
SHEETS = {
    "power_stage": ("11111111-0000-4000-8000-0000000000a1", "Power stage", "../common/power_stage.kicad_sch", "2", "PWR1"),
    "power_sense": ("11111111-0000-4000-8000-0000000000a2", "Power sense and pads", "../common/power_sense.kicad_sch", "3", "PWR2"),
    "logic_mcu": ("22222222-0000-4000-8000-0000000000a1", "Logic MCU and I/O", "../common/logic_mcu.kicad_sch", "4", "LOG1"),
    "logic_drive": ("22222222-0000-4000-8000-0000000000a2", "Logic gate drive and supplies", "../common/logic_drive.kicad_sch", "5", "LOG2"),
    "interface": ("33333333-0000-4000-8000-0000000000a3", "Interface", "interface.kicad_sch", "6", "IFC"),
}


def U(*key):
    return str(uuid.uuid5(NS, "/".join(str(k) for k in key)))


def docno(code, variant=None):
    return "ESC-%s-%s-SCH" % (code if variant is None else code + "-" + variant.upper(), REV)


LABEL_ANGLE = {0: 180, 180: 0, 270: 90, 90: 270}
JUSTIFY = {0: "left", 90: "left", 180: "right", 270: "right"}
BL_CAT = {}


def J(just):
    """KiCad has no 'center' justify keyword: centred text simply omits (justify ...)."""
    return "" if just == "center" else " (justify %s)" % just


class Sheet:
    def __init__(self, key, title, projects=("card", "stack"), variant=None):
        self.key, self.title, self.projects, self.variant = key, title, projects, variant
        self.body = []
        self.used = {}
        self.refs = {}

    def _inst(self, ref):
        out = []
        for p in self.projects:
            out.append("(project %s (path %s (reference %s) (unit 1)))" % (
                q(PROJECTS[p]), q("/%s/%s" % (ROOT_UUID[p], SHEETS[self.key][0])), q(ref)))
        return "(instances " + " ".join(out) + ")"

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

    def place(self, libsym, ref, value, x, y, nets, fp=None, props=None, dnp=False, big=False):
        lib, sym = BL.ALL_SYMS[libsym]
        self.used[libsym] = (lib, sym)
        x, y = round(x / 2.54) * 2.54, round(y / 2.54) * 2.54  # keep pin ends on the 1.27 mm connection grid
        assert ref not in self.refs, "duplicate ref " + ref
        self.refs[ref] = x
        pr = {"Reference": ref, "Value": value, "Footprint": fp or sym.footprint, "Datasheet": sym.datasheet,
              "Description": sym.desc}
        pr.update(sym.props)
        if props:
            pr.update(props)
        lines = ["(symbol (lib_id %s) (at %s %s 0) (unit 1) (exclude_from_sim no) (in_bom %s) (on_board %s) (dnp %s) (fields_autoplaced yes) (uuid %s)"
                 % (q(lib + ":" + libsym), f(x), f(y), "yes" if sym.in_bom else "no", "yes" if sym.on_board else "no",
                    "yes" if dnp else "no", q(U(self.key, "sym", ref)))]
        wide = len(sym.pins) > 3 or libsym.startswith("Conn")
        ymax = max([p[4] for p in sym.pins] + [3.81])
        ymin = min([p[4] for p in sym.pins] + [-3.81])
        if wide:
            rx, ry, rj, vx, vy, vj = x, y - ymax - 3.5, "center", x, y - ymin + 3.5, "center"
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
        for typ, num, name, px, py, ang, ln, hidden in sym.pins:
            if typ == "no_connect":
                continue
            net = nets.get(num, nets.get(name))
            if net is None:
                raise SystemExit("%s pin %s (%s) has no net" % (ref, num, name))
            sx, sy = x + px, y - py
            if net == "NC":
                self.noconn(sx, sy)
            else:
                self.label(net, sx, sy, LABEL_ANGLE[ang])

    def render(self):
        out = ["(kicad_sch", "\t(version 20260306)", '\t(generator "openesc_tools")', '\t(generator_version "1.0")',
               "\t(uuid %s)" % q(U(self.key, "sheet", self.variant or "")), '\t(paper "A3")',
               "\t(title_block (title %s) (date %s) (rev %s) (company \"Studio Sanka\") (comment 2 %s) (comment 3 %s))"
               % (q(self.title), q(DATE), q(REV), q(DRAWN), q(docno(SHEETS[self.key][4], self.variant))), "\t(lib_symbols"]
        for name, (lib, sym) in sorted(self.used.items()):
            out.append("\t\t" + sym.render(prefix=lib + ":", indent="\t\t"))
        out.append("\t)")
        out.extend("\t" + b for b in self.body)
        out.append("\t(embedded_fonts no)")
        out.append(")")
        return "\n".join(out) + "\n"


# =============================================================================================
# POWER (spec section 3)
# =============================================================================================
def build_power_stage():
    s = Sheet("power_stage", "OpenESC Power Stage")
    s.text("POWER STAGE (100-series), spec 3.1-3.3. Nets are global labels; see docs/ESC_Design_Spec.md", 20, 22, 3.0, True)
    s.text("3.1-3.2  Half-bridges and gate networks", 20, 32, 2.0, True)
    for i, ph in enumerate("ABC"):
        x0 = 100 + i * 115
        hi, lo = 62, 117
        s.text("Phase " + ph, x0 - 50, 46, 2.0, True)
        s.place("IRFB3206PBF", "Q%d" % (101 + 2 * i), "IRFB3206PBF", x0, hi, {"G": "G_%sH" % ph, "D": "VBAT", "S": "PHASE_" + ph})
        s.place("IRFB3206PBF", "Q%d" % (102 + 2 * i), "IRFB3206PBF", x0, lo, {"G": "G_%sL" % ph, "D": "PHASE_" + ph, "S": "PGND"})
        # gate resistor | turn-off diode (anode = gate side, cathode = driver side) | pulldown (high side: gate->source)
        s.place("MFR0W4F100JA50", "R%d" % (101 + 2 * i), "10R", x0 - 24, hi, {"1": "HO_" + ph, "2": "G_%sH" % ph})
        s.place("UF4007", "D%d" % (101 + 2 * i), "UF4007", x0 - 40, hi, {"A": "G_%sH" % ph, "K": "HO_" + ph})
        s.place("MFR0W4F1002A50", "R%d" % (107 + 2 * i), "10k", x0 - 56, hi, {"1": "G_%sH" % ph, "2": "PHASE_" + ph})
        s.place("MFR0W4F100JA50", "R%d" % (102 + 2 * i), "10R", x0 - 24, lo, {"1": "LO_" + ph, "2": "G_%sL" % ph})
        s.place("UF4007", "D%d" % (102 + 2 * i), "UF4007", x0 - 40, lo, {"A": "G_%sL" % ph, "K": "LO_" + ph})
        s.place("MFR0W4F1002A50", "R%d" % (108 + 2 * i), "10k", x0 - 56, lo, {"1": "G_%sL" % ph, "2": "PGND"})
    s.text("3.3  DC bus, shunt, protection", 20, 150, 2.0, True)
    y = 178
    s.place("EKY-500ETD471MJ30S", "C101", "470uF/50V", 40, y, {"1": "VBAT", "2": "PGND"})
    s.place("EKY-500ETD471MJ30S", "C102", "470uF/50V", 60, y, {"1": "VBAT", "2": "PGND"})
    for k, c in enumerate((103, 104, 105)):
        s.place("CD1H106KC9IER2F100", "C%d" % c, "10uF/50V", 85 + 15 * k, y, {"1": "VBAT", "2": "PGND"})
    s.place("P6KE33A", "D107", "P6KE33A", 145, y, {"A": "GND", "K": "VBAT"})
    s.place("SBH-M-R001F", "RS101", "1mR 3W", 200, y, {"1": "PGND", "3": "PGND", "2": "GND", "4": "GND"})
    s.place("NetTie_2", "NT101", "NetTie", 250, y, {"A": "PGND", "B": "ISENSE_P"})
    s.place("NetTie_2", "NT102", "NetTie", 290, y, {"A": "GND", "B": "ISENSE_N"})
    s.text("PGND and GND join only through RS101. Kelvin taps via NT101 / NT102.", 200, 160, 1.5)
    s.text("Power flags: nets driven from outside the schematic", 20, 200, 1.5)
    for k, n in enumerate(("VBAT", "GND", "PGND")):
        s.place("PWR_FLAG", "#FLG10%d" % (k + 1), "PWR_FLAG", 60 + 30 * k, 215, {"1": n})
    return s


def build_power_sense():
    s = Sheet("power_sense", "OpenESC Power Sense")
    s.text("POWER SENSE AND PADS (100-series), spec 3.4-3.6", 20, 22, 3.0, True)
    s.text("3.4  Back-EMF dividers (25.2 V -> 2.29 V, ratio 1/11). Neutral and VBAT are derived in firmware (v0.2)", 20, 36, 2.0, True)
    y = 62
    x = 40
    for ph, (rt, rb) in zip("ABC", ((113, 114), (115, 116), (117, 118))):
        s.place("MFR0W4F1002A50", "R%d" % rt, "10k", x, y, {"1": "PHASE_" + ph, "2": "BEMF_" + ph})
        s.place("MFR0W4F1001A50", "R%d" % rb, "1k", x + 14, y, {"1": "BEMF_" + ph, "2": "GND"})
        x += 32
    s.text("3.6  Wire pads (14 AWG), test points", 20, 95, 2.0, True)
    pads = (("P101", "VBAT", "BAT+"), ("P102", "GND", "BAT-"), ("P103", "PHASE_A", "MOT A"), ("P104", "PHASE_B", "MOT B"), ("P105", "PHASE_C", "MOT C"))
    for k, (r, n, v) in enumerate(pads):
        s.place("WirePad", r, v, 40 + 35 * k, 120, {"1": n})
    for k, (r, n) in enumerate((("TP4", "PHASE_A"), ("TP5", "PHASE_B"), ("TP6", "PHASE_C"))):
        s.place("TestPoint", r, "TP " + n, 240 + 20 * k, 120, {"1": n})
    s.text("3.6  FET tab bolts (3.2 mm PTH in each tab pad) and mounting holes", 20, 155, 2.0, True)
    tab = ["VBAT", "PHASE_A", "VBAT", "PHASE_B", "VBAT", "PHASE_C"]
    for k in range(6):
        s.place("MountingHole_Pad", "H%d" % (101 + k), "Tab bolt Q%d (%s)" % (101 + k, tab[k]), 40 + 30 * k, 185, {"1": tab[k]})
    for k in range(4):
        s.place("MountingHole", "H%d" % (107 + k), "M3 NPTH", 260 + 25 * k, 185, {})
    s.text("NOTE: the stock TO-220 TabDown footprint carries its own NPTH. Resolve against H101-H106 at layout.", 20, 215, 1.5)
    return s


# =============================================================================================
# LOGIC (spec section 4)
# =============================================================================================
MCU_NETS = {
    "1": "MCLR", "2": "OA_OUT", "3": "ISNS_F", "4": "OA_FB", "5": "BEMF_A", "6": "BEMF_B", "7": "BEMF_C",
    "8": "GND", "9": "DRV_SD", "10": "LED_DRV", "11": "SIG_MCU", "12": "TLM", "13": "+3V3", "14": "PGED",
    "15": "PGEC", "16": "NC", "17": "NC", "18": "NC", "19": "GND", "20": "VCAP", "21": "CH_IN", "22": "CL_IN",
    "23": "BH_IN", "24": "BL_IN", "25": "AH_IN", "26": "AL_IN", "27": "GND", "28": "+3V3",
}


def build_logic_mcu():
    s = Sheet("logic_mcu", "OpenESC Logic MCU")
    s.text("LOGIC MCU AND I/O (200-series), spec 4.1, 4.5, 4.6. Pin map: docs/PIN_ASSIGNMENT.md", 20, 22, 3.0, True)
    s.place("dsPIC33EP64MC202-E_SP", "U201", "dsPIC33EP64MC202-E/SP", 110, 85, MCU_NETS)
    s.text("ANALOG BUDGET (spec v0.2): the 28-pin part has 6 analog pins. OA2 uses pins 2,3,4; BEMF_A/B/C use 5,6,7.", 20, 145, 1.5, True)
    s.text("VBAT is read from the high-side phase divider during PWM on-time; neutral is computed in firmware; no temperature sensor.", 20, 150, 1.5)
    s.text("OA2: IN+ = pin 3 (ISNS_F), IN- = pin 4 (OA_FB), OUT = pin 2 (OA_OUT). Pins 16-18 unused. Pins 9/10 (OSC) used as GPIO.", 20, 155, 1.5)
    s.text("4.6  Pads, ICSP, test points, mounting", 200, 34, 2.0, True)
    s.place("WirePad", "P201", "SIG", 230, 55, {"1": "SIG_IN"})
    s.place("WirePad", "P202", "GND", 265, 55, {"1": "GND"})
    s.place("WirePad", "P203", "TLM", 300, 55, {"1": "TLM"})
    s.place("Conn_01x06", "J203", "ICSP (pads)", 365, 70, {"1": "MCLR", "2": "+3V3", "3": "GND", "4": "PGED", "5": "PGEC", "6": "NC"})
    s.text("J203: 1 MCLR, 2 +3V3, 3 GND, 4 PGED (RB5), 5 PGEC (RB6), 6 NC", 330, 100, 1.5)
    for k, (r, n) in enumerate((("TP1", "+12V"), ("TP2", "+3V3"), ("TP3", "GND"), ("TP7", "ISNS_F"), ("TP9", "DRV_SD"))):
        s.place("TestPoint", r, "TP " + n, 215 + 18 * k, 115, {"1": n})
    for k in range(4):
        s.place("MountingHole", "H%d" % (201 + k), "M3 NPTH", 330 + 20 * k, 135, {})
    s.text("4.5  Sensing and I/O", 20, 175, 2.0, True)
    y = 200
    sens = [
        ("MFR0W4F1001A50", "R203", "1k", {"1": "ISENSE_P", "2": "ISNS_F"}),
        ("C322C104K5R5TA7301", "C219", "100nF/50V", {"1": "ISNS_F", "2": "ISENSE_N"}),
        ("MFR0W4F1002A50", "R204", "10k", {"1": "OA_OUT", "2": "OA_FB"}),
        ("MFR0W4F1001A50", "R205", "1k", {"1": "OA_FB", "2": "ISENSE_N"}),
        ("MFR0W4F1001A50", "R208", "1k", {"1": "SIG_IN", "2": "SIG_MCU"}),
        ("MFR0W4F1002A50", "R209", "10k", {"1": "SIG_MCU", "2": "GND"}),
        ("MFR0W4F1001A50", "R210", "1k", {"1": "LED_DRV", "2": "LED_A"}),
        ("XL-302SURD", "LED201", "RED 3mm", {"A": "LED_A", "K": "GND"}),
        ("MFR0W4F1002A50", "R201", "10k", {"1": "MCLR", "2": "+3V3"}),
    ]
    for k, (lib, ref, val, nets) in enumerate(sens):
        s.place(lib, ref, val, 30 + 20 * k, y, nets)
    return s


def build_logic_drive():
    s = Sheet("logic_drive", "OpenESC Logic Drive")
    s.text("GATE DRIVE AND SUPPLIES (200-series), spec 4.2-4.4", 20, 22, 3.0, True)
    s.text("4.2-4.3  IR2110 drivers, bootstrap and decoupling", 20, 34, 2.0, True)
    for i, ph in enumerate("ABC"):
        y = 62 + 55 * i
        s.place("IR2110PBF", "U%d" % (202 + i), "IR2110PBF", 150, y, {
            "1": "LO_" + ph, "2": "GND", "3": "+12V", "5": "PHASE_" + ph, "6": "VB_" + ph, "7": "HO_" + ph,
            "9": "+3V3", "10": ph + "H_IN", "11": "DRV_SD", "12": ph + "L_IN", "13": "GND"})
        bx = 225
        s.place("UF4007", "D%d" % (201 + i), "UF4007", bx, y, {"A": "+12V", "K": "VB_" + ph})
        s.place("CD1H106KC9IER2F100", "C%d" % (201 + i), "10uF/50V", bx + 16, y, {"1": "VB_" + ph, "2": "PHASE_" + ph})
        s.place("CD1H106KC9IER2F100", "C%d" % (204 + i), "10uF/50V", bx + 32, y, {"1": "+12V", "2": "GND"})
        s.place("C322C104K5R5TA7301", "C%d" % (207 + i), "100nF/50V", bx + 48, y, {"1": "+12V", "2": "GND"})
        s.place("C322C104K5R5TA7301", "C%d" % (210 + i), "100nF/50V", bx + 64, y, {"1": "+3V3", "2": "GND"})
    s.place("MFR0W4F1002A50", "R202", "10k", 340, 62, {"1": "DRV_SD", "2": "+3V3"})
    s.text("R202: drivers disabled until the MCU pulls SD low", 325, 45, 1.5)
    s.text("4.4  Supplies", 20, 185, 2.0, True)
    s.place("L7812CV", "U205", "L7812CV", 60, 215, {"IN": "VBAT", "OUT": "+12V", "GND": "GND"})
    s.place("LD1117V33", "U206", "LD1117V33", 150, 215, {"IN": "+12V", "OUT": "+3V3", "GND": "GND"})
    s.text("U205 tab = GND.  U206 tab = +3V3 (own island, NOT GND).  Different pinouts.", 20, 195, 1.5)
    caps = [("C213", "VBAT", "GND", "10uF/50V", "CD1H106KC9IER2F100"), ("C214", "+12V", "GND", "10uF/50V", "CD1H106KC9IER2F100"),
            ("C215", "+3V3", "GND", "10uF/50V", "CD1H106KC9IER2F100"), ("C216", "VCAP", "GND", "10uF/50V", "CD1H106KC9IER2F100"),
            ("C217", "+3V3", "GND", "100nF/50V", "C322C104K5R5TA7301"), ("C218", "+3V3", "GND", "100nF/50V", "C322C104K5R5TA7301")]
    for k, (r, a, b, v, lib) in enumerate(caps):
        s.place(lib, r, v, 220 + 18 * k, 215, {"1": a, "2": b})
    return s


# =============================================================================================
# INTERFACE SHEETS (spec section 5)
# =============================================================================================
GATE = {1: "GND", 2: "LO_A", 3: "PHASE_A", 4: "HO_A", 5: "GND", 6: "LO_B", 7: "PHASE_B", 8: "HO_B", 9: "GND",
        10: "LO_C", 11: "PHASE_C", 12: "HO_C"}
SENSE = {1: "VBAT", 2: "VBAT", 3: "GND", 4: "GND", 5: "BEMF_A", 6: "BEMF_B", 7: "BEMF_C", 8: "NC", 9: "GND",
         10: "ISENSE_P", 11: "ISENSE_N", 12: "NC"}


def build_interface(variant):
    s = Sheet("interface", "OpenESC Interface (%s)" % ("Card" if variant == "card" else "Stack"),
              projects=(variant,), variant=variant)
    if variant == "card":
        s.text("VARIANT A (CARD): NO INTERFACE CONNECTORS", 20, 25, 3.0, True)
        s.text("Power and logic sections share one board. The nets below cross the section boundary as copper; they are joined by global labels.", 20, 40, 1.8)
        s.text("Gate: HO_x, LO_x, PHASE_x.   Sense / power: BEMF_A/B/C, BEMF_N, ISENSE_P, ISENSE_N, TEMP, VBAT, GND.", 20, 50, 1.8)
        s.text("J101, J102, J201 and J202 exist only in Variant B (hardware/stack).", 20, 60, 1.8)
        return s
    s.text("VARIANT B (STACK): 1x12 2.54 mm HEADERS, spec section 5", 20, 25, 3.0, True)
    s.text("Mated pairs: J101 <-> J201 (gate), J102 <-> J202 (sense/power). Male on the power board top, female on the logic board bottom. No high current crosses the headers.", 20, 36, 1.5)
    for k, (ref, val, nets) in enumerate((("J101", "Gate (male, power board)", GATE), ("J201", "Gate (female, logic board)", GATE),
                                          ("J102", "Sense/Power (male, power board)", SENSE), ("J202", "Sense/Power (female, logic board)", SENSE))):
        s.place("Conn_01x12", ref, val, 60 + 95 * k, 100, {str(i): n for i, n in nets.items()},
                fp=("Connector_PinSocket_2.54mm:PinSocket_1x12_P2.54mm_Vertical" if ref in ("J201", "J202") else None))
    s.text("J102/J202 pins 8 and 12 are reserved (no connect): BEMF_N and TEMP were removed in spec v0.2.", 20, 144, 1.5)
    s.text("Power side: route PHASE_x header pins from the HIGH-SIDE SOURCE pin of each FET (Kelvin), not the motor pad.", 20, 150, 1.5)
    s.text("Mark pin 1 on both boards and add an asymmetric feature so the stack cannot be mated rotated 180 degrees.", 20, 156, 1.5)
    return s


# =============================================================================================
# ROOT SHEETS + PROJECT FILES
# =============================================================================================
def build_root(variant):
    name = PROJECTS[variant]
    title = "OpenESC %s" % ("Card (A)" if variant == "card" else "Stack (B)")
    out = ["(kicad_sch", "\t(version 20260306)", '\t(generator "openesc_tools")', '\t(generator_version "1.0")',
           "\t(uuid %s)" % q(ROOT_UUID[variant]), '\t(paper "A3")',
           "\t(title_block (title %s) (date %s) (rev %s) (company \"Studio Sanka\") (comment 2 %s) (comment 3 %s))"
           % (q(title), q(DATE), q(REV), q(DRAWN), q(docno("ROOT", variant))),
           "\t(lib_symbols)"]
    for n, (key, (suid, nm, file, page, code)) in enumerate(SHEETS.items()):
        x, y = 30 + (n % 2) * 100, 50 + (n // 2) * 40
        out.append("\t(sheet (at %s %s) (size 80 22) (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no) (fields_autoplaced yes) "
                   "(stroke (width 0.1524) (type solid)) (fill (color 0 0 0 0.0)) (uuid %s) "
                   "(property \"Sheetname\" %s (at %s %s 0) (effects (font (size 1.27 1.27)) (justify left bottom))) "
                   "(property \"Sheetfile\" %s (at %s %s 0) (effects (font (size 1.27 1.27)) (justify left top))) "
                   "(instances (project %s (path %s (page %s)))))"
                   % (x, y, q(suid), q(nm), x, f(y - 0.7), q(file), x, f(y + 22.6), q(name), q("/" + ROOT_UUID[variant]), q(page)))
    out.append('\t(text "OPENESC - %s" (exclude_from_sim no) (at 30 30 0) (effects (font (size 4 4) bold) (justify left bottom)) (uuid %s))'
               % (title.upper().replace("OPENESC ", ""), q(U("root", variant, "t1"))))
    out.append('\t(text "Open-source through-hole BLDC ESC, 3S-6S / 30 A. Generated by tools/gen_schematic.py from docs/ESC_Design_Spec.md" (exclude_from_sim no) (at 30 38 0) (effects (font (size 1.8 1.8))) (uuid %s))' % q(U("root", variant, "t2")))
    out.append('\t(sheet_instances (path "/" (page "1")))')
    out.append("\t(embedded_fonts no)")
    out.append(")")
    return "\n".join(out) + "\n"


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
               nc("Power", 0, clearance=0.5, track_width=2.0),   # spec 6.1: >=0.5 mm between VBAT/PHASE/PGND/GND, outer layers
               nc("Gate", 1, track_width=0.5),                    # spec 6.4.3
               nc("Sense", 2, track_width=0.25)]                  # spec 6.4.6
    pats = [{"netclass": "Power", "pattern": p} for p in ("VBAT", "PGND", "GND", "PHASE_*")]
    pats += [{"netclass": "Gate", "pattern": p} for p in ("G_*", "HO_*", "LO_*", "VB_*")]
    pats += [{"netclass": "Sense", "pattern": p} for p in ("BEMF_*", "ISENSE_*", "ISNS_F", "OA_*")]
    return classes, pats


def write_project(variant):
    d = HW / variant
    d.mkdir(parents=True, exist_ok=True)
    name = PROJECTS[variant]
    (d / (name + ".kicad_sch")).write_text(build_root(variant), encoding="utf-8")
    (d / "interface.kicad_sch").write_text(build_interface(variant).render(), encoding="utf-8")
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
    pro["text_variables"] = {"VARIANT": "Card" if variant == "card" else "Stack", "REV": REV}
    pro["sheets"] = [[ROOT_UUID[variant], "Root"]] + [[v[0], v[1]] for v in SHEETS.values()]
    wks = "../common/" + WKS
    pro["schematic"]["page_layout_descr_file"] = wks
    pro["pcbnew"]["page_layout_descr_file"] = wks
    (d / (name + ".kicad_pro")).write_text(json.dumps(pro, indent=2) + "\n", encoding="utf-8")
    # placeholder outline from spec section 0 (card ~60x110 mm; stack panel ~60x125 mm = 2 boards 60x60 + snap line)
    w, h = (60, 110) if variant == "card" else (60, 125)
    outline = ('\t(gr_rect (start 100 100) (end %d %d) (stroke (width 0.05) (type default)) (fill no) (layer "Edge.Cuts") (uuid %s))\n'
               % (100 + w, 100 + h, q(U("outline", variant))))
    pcb = (ROOT / "tools" / "templates" / "empty_4layer.kicad_pcb").read_text(encoding="utf-8")
    pcb = pcb.replace('\t(net 0 "")', outline + '\t(net 0 "")')
    (d / (name + ".kicad_pcb")).write_text(pcb, encoding="utf-8")
    (d / (name + ".kicad_dru")).write_text((ROOT / "tools" / "templates" / "openesc.kicad_dru").read_text(encoding="utf-8"), encoding="utf-8")


def main():
    BL.main()
    BL_CAT.update(json.loads((HW / "lib" / "parts.json").read_text(encoding="utf-8")))
    common = HW / "common"
    common.mkdir(parents=True, exist_ok=True)
    for old in ("power.kicad_sch", "logic.kicad_sch"):
        if (common / old).exists():
            (common / old).unlink()
    for key, fn in (("power_stage", build_power_stage), ("power_sense", build_power_sense),
                    ("logic_mcu", build_logic_mcu), ("logic_drive", build_logic_drive)):
        (common / (key + ".kicad_sch")).write_text(fn().render(), encoding="utf-8")
        # stub project so the Studio Sanka drawing sheet also applies when a common sheet is opened directly
        stub = json.loads((ROOT / "tools" / "templates" / "project.kicad_pro.json").read_text(encoding="utf-8"))
        stub["meta"]["filename"] = key + ".kicad_pro"
        stub["schematic"]["page_layout_descr_file"] = WKS
        stub["pcbnew"]["page_layout_descr_file"] = WKS
        (common / (key + ".kicad_pro")).write_text(json.dumps(stub, indent=2) + "\n", encoding="utf-8")
    for v in PROJECTS:
        write_project(v)
    print("generated: 4 shared sheets + card/ + stack/")


if __name__ == "__main__":
    main()
