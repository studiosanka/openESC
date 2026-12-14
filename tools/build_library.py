#!/usr/bin/env python3
"""Build the OpenESC KiCad libraries from LCSC/EasyEDA data.

Inputs : hardware/lib/lcsc_raw/<LCSC>.json   (from tools/lcsc_fetch.py)
         hardware/bom/ESC_BOM_LCSC.csv
Outputs: hardware/lib/OpenESC_LCSC.kicad_sym   one symbol per BOM line, LCSC part number in every symbol
         hardware/lib/OpenESC_Misc.kicad_sym   generic symbols (pads, headers, net ties, test points ...)
         hardware/lib/OpenESC.pretty/*.kicad_mod   footprints (LCSC-converted + datasheet-derived + generic)
         hardware/lib/parts.json               machine-readable catalogue used by gen_schematic.py

Symbol pin names/numbers come from the LCSC data (cross-checked against the datasheets in
docs/datasheets - see docs/DATASHEET_VERIFICATION.md). Symbol artwork is generated, not copied.
"""
import csv
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kicadlib import Fp, Sym, sym_lib  # noqa: E402
import easyeda_fp  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LIB = ROOT / "hardware" / "lib"
RAW = LIB / "lcsc_raw"
PRETTY = LIB / "OpenESC.pretty"
DS_REL = "${KIPRJMOD}/../../docs/datasheets/"
TO220_FP = "Package_TO_SOT_THT:TO-220-3_Horizontal_TabDown"  # spec section 3.1 / 4.4

# symbol name -> (lcsc, shape)
PARTS = {
    "dsPIC33EP64MC202-E_SP": ("C647284", "mcu"),
    "IR2110PBF": ("C2967", "ir2110"),
    "IRFB3206PBF": ("C2642", "nmos"),
    "L7812CV": ("C105651", "reg7812"),
    "LD1117V33": ("C283467", "ld1117"),
    "EKY-500ETD471MJ30S": ("C2972615", "cp"),
    "CD1H106KC9IER2F100": ("C2761740", "c"),
    "C322C104K5R5TA7301": ("C600235", "c"),
    "UF4007": ("C54426167", "diode"),
    "P6KE33A": ("C10256", "tvs"),
    "XL-302SURD": ("C2895470", "led"),
    "MFR0W4F100JA50": ("C57437", "r"),
    "MFR0W4F1002A50": ("C57436", "r"),
    "MFR0W4F1001A50": ("C57435", "r"),
    "SBH-M-R001F": ("C695946", "shunt"),
}

MCU_SHORT = {
    1: "~{MCLR}", 2: "RA0/AN0/OA2OUT", 3: "RA1/AN1/C2IN1+", 4: "RB0/AN2/C2IN1-", 5: "RB1/AN3/OA1OUT",
    6: "RB2/AN4/C1IN1+", 7: "RB3/AN5/C1IN1-", 8: "VSS", 9: "RA2/OSC1", 10: "RA3/OSC2", 11: "RB4/RP36/FLT32",
    12: "RA4/RP20", 13: "VDD", 14: "RB5/PGED2", 15: "RB6/PGEC2", 16: "RB7/RP39", 17: "RB8/RP40",
    18: "RB9/RP41", 19: "VSS", 20: "VCAP", 21: "RB10/PWM3H", 22: "RB11/PWM3L", 23: "RB12/PWM2H",
    24: "RB13/PWM2L", 25: "RB14/PWM1H", 26: "RB15/PWM1L", 27: "AVSS", 28: "AVDD",
}


def load_raw(lcsc):
    p = RAW / (lcsc + ".json")
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))["result"]


def lcsc_pins(d):
    """[(number, name)] from the EasyEDA symbol."""
    out = []
    for l in d["dataStr"]["shape"]:
        if l.startswith("P~"):
            s = l.split("^^")
            out.append((s[4].split("~")[4], s[3].split("~")[4]))
    return sorted(out, key=lambda t: int(t[0]) if t[0].isdigit() else 999)


# --------------------------------------------------------------------------- symbol artwork
def box(sym, left, right, bottom=(), top=(), width=None, pitch=2.54, plen=5.08):
    """left/right: list of (type, number, name) top-to-bottom. bottom/top: same, left-to-right."""
    n = max(len(left), len(right), 1)
    maxname = max([len(p[2]) for p in list(left) + list(right)] + [4])
    w = width or max(10.16, round((2 * maxname * 1.1 * 1.27 / 2.54 + 1)) * 2.54 / 1.0 * 0.5)
    w = width or max(10.16, (int(maxname * 1.27 * 1.0 / 2.54) + 2) * 2.54)
    half_w = round(w / 2 / 1.27) * 1.27
    h = n * pitch
    hh = round(h / 2 / 1.27) * 1.27 + 1.27 * (0 if (n * pitch / 2) % 1.27 == 0 else 1)
    y0 = (n - 1) * pitch / 2
    top_y = y0 + pitch / 2
    bot_y = -y0 - pitch / 2
    extra_b = 2.54 if bottom else 0
    sym.rect(-half_w, top_y, half_w, bot_y - extra_b)
    for i, (t, num, name) in enumerate(left):
        sym.pin(t, num, name, -half_w - plen, y0 - i * pitch, 0, plen)
    for i, (t, num, name) in enumerate(right):
        sym.pin(t, num, name, half_w + plen, y0 - i * pitch, 180, plen)
    for i, (t, num, name) in enumerate(bottom):
        x = (i - (len(bottom) - 1) / 2) * 5.08
        sym.pin(t, num, name, x, bot_y - extra_b - plen, 90, plen)
    for i, (t, num, name) in enumerate(top):
        x = (i - (len(top) - 1) / 2) * 5.08
        sym.pin(t, num, name, x, top_y + plen, 270, plen)
    return sym


def art_r(sym, p1, p2):
    sym.rect(-1.016, -2.54, 1.016, 2.54, fill="none")
    sym.pin("passive", p1, "~", 0, 3.81, 270, 1.27)
    sym.pin("passive", p2, "~", 0, -3.81, 90, 1.27)


def art_c(sym, p1, p2, polar=False):
    sym.poly([(-2.032, 0.762), (2.032, 0.762)], width=0.508)
    sym.poly([(-2.032, -0.762), (2.032, -0.762)], width=0.508)
    if polar:
        sym.text("+", -3.0, 1.9)
    sym.pin("passive", p1, "+" if polar else "~", 0, 3.81, 270, 3.048)
    sym.pin("passive", p2, "-" if polar else "~", 0, -3.81, 90, 3.048)


def art_d(sym, pa, pk, led=False):
    """Anode on top, cathode (bar) at the bottom."""
    sym.poly([(-1.27, 1.27), (1.27, 1.27), (0, -1.27), (-1.27, 1.27)], fill="none")
    sym.poly([(-1.27, -1.27), (1.27, -1.27)])
    if led:
        sym.poly([(1.9, 0.6), (3.2, 1.9)])
        sym.poly([(1.9, -0.6), (3.2, 0.7)])
    sym.pin("passive", pa, "A", 0, 3.81, 270, 2.54)
    sym.pin("passive", pk, "K", 0, -3.81, 90, 2.54)


def art_nmos(sym, g, d, s):
    sym.poly([(-2.54, 0), (-0.762, 0)])
    sym.poly([(-0.762, 1.905), (-0.762, -1.905)])
    sym.poly([(0, 2.286), (0, 1.27)])
    sym.poly([(0, 0.635), (0, -0.635)])
    sym.poly([(0, -1.27), (0, -2.286)])
    sym.poly([(0, 1.905), (2.54, 1.905), (2.54, 2.54)])
    sym.poly([(0, -1.905), (2.54, -1.905), (2.54, -2.54)])
    sym.poly([(0, 0), (2.54, 0), (2.54, -1.905)])
    sym.poly([(0.254, 0), (1.27, 0.381), (1.27, -0.381), (0.254, 0)], fill="outline")
    sym.pin("passive", g, "G", -5.08, 0, 0, 2.54)
    sym.pin("passive", d, "D", 2.54, 5.08, 270, 2.54)
    sym.pin("passive", s, "S", 2.54, -5.08, 90, 2.54)


def make_symbol(name, lcsc, shape, row, d, fp_name):
    ds = DS_FILES.get(lcsc, "")
    s = Sym(name, ref="U", value=name,
            footprint=fp_name, datasheet=(DS_REL + ds) if ds else "",
            desc="%s - %s" % (row["Manufacturer"], row["Description"]),
            props={"LCSC": lcsc, "MPN": row["Manufacturer Part Number"], "Manufacturer": row["Manufacturer"],
                   "Package": row["Package"]})
    pins = dict(lcsc_pins(d)) if d else {}
    if shape == "mcu":
        s.ref = "U"
        names = {int(n): nm for n, nm in pins.items()}
        typ = {}
        for n in range(1, 29):
            t = "bidirectional"
            if n == 1:
                t = "input"
            elif n in (8, 13, 19, 27, 28):
                t = "power_in"
            elif n == 20:
                t = "passive"
            typ[n] = t
        left = [(typ[n], str(n), MCU_SHORT[n]) for n in range(1, 15)]
        right = [(typ[n], str(n), MCU_SHORT[n]) for n in range(28, 14, -1)]
        box(s, left, right, width=38.1)
        s.props["PinFunctions"] = " ; ".join("%d=%s" % (n, names.get(n, "")) for n in range(1, 29))
    elif shape == "ir2110":
        T = {"LO": "output", "COM": "power_in", "VCC": "power_in", "NC": "no_connect", "VS": "passive", "VB": "passive",
             "HO": "output", "VDD": "power_in", "HIN": "input", "SD": "input", "LIN": "input", "VSS": "power_in"}
        left = [(T[pins[str(n)]], str(n), pins[str(n)]) for n in range(1, 8)]
        right = [(T[pins[str(n)]], str(n), pins[str(n)]) for n in range(14, 7, -1)]
        box(s, left, right, width=12.7)
    elif shape == "nmos":
        s.ref = "Q"
        art_nmos(s, "1", "2", "3")
        assert pins == {"1": "G", "2": "D", "3": "S"}, pins
    elif shape in ("reg7812", "ld1117"):
        if shape == "reg7812":
            assert pins == {"1": "INPUT", "2": "GND", "3": "OUTPUT"}, pins
            box(s, [("power_in", "1", "IN")], [("power_out", "3", "OUT")], bottom=[("power_in", "2", "GND")], width=10.16)
        else:
            assert pins == {"1": "GND", "2": "VOUT", "3": "VIN"}, pins
            box(s, [("power_in", "3", "IN")], [("power_out", "2", "OUT")], bottom=[("power_in", "1", "GND")], width=10.16)
        s.ref = "U"
    elif shape == "r":
        s.ref = "R"
        art_r(s, "1", "2")
    elif shape == "c":
        s.ref = "C"
        art_c(s, "1", "2")
    elif shape == "cp":
        s.ref = "C"
        art_c(s, "1", "2", polar=True)
    elif shape in ("diode", "tvs", "led"):
        s.ref = "LED" if shape == "led" else "D"
        inv = {v: k for k, v in pins.items()}
        a = inv.get("A")
        k = inv.get("K") or inv.get("C")
        art_d(s, a, k, led=(shape == "led"))
        s.value = name
    elif shape == "shunt":
        s.ref = "RS"
        s.rect(-2.54, 2.54, 2.54, -2.54, fill="none")
        s.text("1mR", 0, 0)
        s.pin("passive", "1", "A1", -5.08, 1.27, 0, 2.54)
        s.pin("passive", "3", "A2", -5.08, -1.27, 0, 2.54)
        s.pin("passive", "2", "B1", 5.08, 1.27, 180, 2.54)
        s.pin("passive", "4", "B2", 5.08, -1.27, 180, 2.54)
        s.props["Note"] = "Pins 1+3 = one shunt terminal, 2+4 = other terminal (two prongs per leg)"
    return s


# --------------------------------------------------------------------------- generic symbols
def misc_symbols():
    out = []
    s = Sym("NetTie_2", ref="NT", value="NetTie", footprint="NetTie:NetTie-2_SMD_Pad0.5mm",
            desc="Net tie, 2 pins", keywords="net tie short", in_bom=False)
    s.poly([(-0.762, 0), (0.762, 0)], width=0.508)
    s.pin("passive", "1", "A", -2.54, 0, 0, 1.778)
    s.pin("passive", "2", "B", 2.54, 0, 180, 1.778)
    out.append(s)

    s = Sym("WirePad", ref="P", value="Pad", footprint="OpenESC:WirePad_14AWG_Drill2.2_Pad4.5",
            desc="Solder wire pad, 1 pin (2.2 mm drill, 4.5 mm pad)")
    s.circle(0, 0, 1.27)
    s.pin("passive", "1", "1", -3.81, 0, 0, 2.54)
    out.append(s)

    s = Sym("TestPoint", ref="TP", value="TestPoint", footprint="TestPoint:TestPoint_THTPad_D1.5mm_Drill0.7mm",
            desc="Test point", in_bom=False)
    s.circle(0, 1.27, 0.635)
    s.pin("passive", "1", "1", 0, -1.27, 90, 2.54)
    out.append(s)

    s = Sym("MountingHole", ref="H", value="MountingHole", footprint="MountingHole:MountingHole_3.2mm_M3",
            desc="M3 NPTH mounting hole", in_bom=False)
    s.circle(0, 0, 1.27)
    out.append(s)

    s = Sym("MountingHole_Pad", ref="H", value="MountingHole_Pad", footprint="MountingHole:MountingHole_3.2mm_M3_Pad",
            desc="M3 plated mounting hole with pad (connected to a net)", in_bom=False)
    s.circle(0, 1.27, 1.27)
    s.pin("passive", "1", "1", 0, -2.54, 90, 2.54)
    out.append(s)

    for n, fpn in ((12, "Connector_PinHeader_2.54mm:PinHeader_1x12_P2.54mm_Vertical"),
                   (6, "Connector_PinHeader_2.54mm:PinHeader_1x06_P2.54mm_Vertical")):
        s = Sym("Conn_01x%02d" % n, ref="J", value="Conn_01x%02d" % n, footprint=fpn, desc="Single row connector")
        y0 = (n - 1) * 1.27
        s.rect(-1.27, y0 + 1.27, 1.27, -y0 - 1.27)
        for i in range(n):
            s.pin("passive", i + 1, "Pin_%d" % (i + 1), -5.08, y0 - i * 2.54, 0, 3.81)
        out.append(s)

    s = Sym("NTC", ref="RT", value="NTC 10k B3950",
            footprint="Capacitor_THT:C_Disc_D3.0mm_W1.6mm_P2.50mm",
            desc="NTC thermistor 10k B~3950, THT (optional/DNP) - LCSC part TBD", props={"LCSC": "TBD"})
    s.rect(-1.016, -2.54, 1.016, 2.54, fill="none")
    s.poly([(-2.54, -2.54), (-2.54, -1.27), (2.54, 1.27)])
    s.pin("passive", "1", "~", 0, 3.81, 270, 1.27)
    s.pin("passive", "2", "~", 0, -3.81, 90, 1.27)
    out.append(s)

    s = Sym("PWR_FLAG", ref="#FLG", value="PWR_FLAG", desc="Power flag (marks a net as driven)", power=True,
            in_bom=False, on_board=False)
    s.poly([(0, 0), (0, 1.27), (1.27, 1.905), (0, 2.54), (-1.27, 1.905), (0, 1.27)])
    s.pin("power_out", "1", "pwr", 0, 0, 90, 0, hide=True)
    out.append(s)
    return out


# --------------------------------------------------------------------------- footprints
def fp_wirepad():
    f = Fp("WirePad_14AWG_Drill2.2_Pad4.5", descr="Wire solder pad for 14 AWG: 2.2 mm drill, 4.5 mm pad (spec 3.6)")
    f.pad("1", "circle", 0, 0, 4.5, 4.5, drill=2.2)
    f.circle(0, 0, 2.6)
    return f


def fp_radial(name, pitch, body_d=None, body_w=None, body_h=None, drill=0.8, pad=1.8, descr=""):
    f = Fp(name, descr=descr, tags="radial capacitor THT")
    f.pad("1", "rect", 0, 0, pad, pad, drill=drill)
    f.pad("2", "circle", pitch, 0, pad, pad, drill=drill)
    if body_d:
        f.circle(pitch / 2, 0, body_d / 2 + 0.1)
        f.text("+", -pad - 0.2, -1.5)
    else:
        cx = pitch / 2
        f.line(cx - body_w / 2, -body_h / 2, cx + body_w / 2, -body_h / 2)
        f.line(cx - body_w / 2, body_h / 2, cx + body_w / 2, body_h / 2)
        f.line(cx - body_w / 2, -body_h / 2, cx - body_w / 2, body_h / 2)
        f.line(cx + body_w / 2, -body_h / 2, cx + body_w / 2, body_h / 2)
    return f


ALL_SYMS = {}


def main():
    PRETTY.mkdir(parents=True, exist_ok=True)
    with open(ROOT / "hardware" / "bom" / "ESC_BOM_LCSC.csv", newline="", encoding="utf-8") as fh:
        bom = {r["LCSC Part Number"]: r for r in csv.DictReader(fh)}

    global DS_FILES
    DS_FILES = {}
    for p in (ROOT / "docs" / "datasheets").glob("*.pdf"):
        for c in re.findall(r"C\d{3,}", p.name):
            DS_FILES[c] = p.name

    catalogue = {}
    syms = []
    fp_written = {}
    for name, (lcsc, shape) in PARTS.items():
        row = bom[lcsc]
        d = load_raw(lcsc)
        fp_name = ""
        if d:
            title = d["packageDetail"]["title"]
            fp = easyeda_fp.convert(title, d["packageDetail"]["dataStr"]["shape"],
                                    descr="%s - converted from LCSC/EasyEDA footprint of %s (%s)" % (title, row["Manufacturer Part Number"], lcsc))
            (PRETTY / (title + ".kicad_mod")).write_text(fp.render(), encoding="utf-8")
            fp_written[title] = lcsc
            fp_name = "OpenESC:" + title
            source = "LCSC/EasyEDA API"
        else:
            source = "datasheet (not in EasyEDA API)"
            if lcsc == "C2972615":  # EKY 470uF 50V radial D10, 5.0 mm pitch (Nippon Chemi-Con KY/EKY series)
                t = "CAP-TH_D10.0-P5.00_EKY-500ETD471MJ30S"
                f = fp_radial(t, 5.0, body_d=10.0, drill=0.9, pad=1.8,
                              descr="Nippon Chemi-Con EKY-500ETD471MJ30S radial 10 mm dia, 5.0 mm pitch, 0.6 mm leads. Pin 1 = +. Verify vs datasheet")
            elif lcsc == "C600235":  # KEMET C322C104K5R5TA, 5.08 mm lead spacing
                t = "CAP-TH_L5.84-W3.18-P5.08_C322C104K5R5TA7301"
                f = fp_radial(t, 5.08, body_w=5.84, body_h=3.18 + 2.0, drill=0.8, pad=1.6,
                              descr="KEMET C322C104K5R5TA7301 radial, 5.08 mm lead spacing; body outline = datasheet max L (C32x table). Verify vs datasheet")
            else:
                raise SystemExit("no footprint rule for " + lcsc)
            (PRETTY / (t + ".kicad_mod")).write_text(f.render(), encoding="utf-8")
            fp_name = "OpenESC:" + t
        use_fp = TO220_FP if shape in ("nmos", "reg7812", "ld1117") else fp_name
        s = make_symbol(name, lcsc, shape, row, d, use_fp)
        syms.append(s)
        catalogue[name] = {"lcsc": lcsc, "footprint": use_fp, "lcsc_footprint": fp_name, "footprint_source": source,
                           "datasheet": DS_FILES.get(lcsc, ""), "mpn": row["Manufacturer Part Number"],
                           "manufacturer": row["Manufacturer"], "ref": s.ref}
    global ALL_SYMS
    ALL_SYMS = {sy.name: ("OpenESC_LCSC", sy) for sy in syms}
    (LIB / "OpenESC_LCSC.kicad_sym").write_text(sym_lib(syms), encoding="utf-8")

    (PRETTY / "WirePad_14AWG_Drill2.2_Pad4.5.kicad_mod").write_text(fp_wirepad().render(), encoding="utf-8")
    misc = misc_symbols()
    ALL_SYMS.update({sy.name: ("OpenESC_Misc", sy) for sy in misc})
    (LIB / "OpenESC_Misc.kicad_sym").write_text(sym_lib(misc), encoding="utf-8")
    (LIB / "parts.json").write_text(json.dumps(catalogue, indent=1), encoding="utf-8")
    print("symbols:", len(syms), "+ misc;  footprints:", len(list(PRETTY.glob("*.kicad_mod"))))


if __name__ == "__main__":
    main()
