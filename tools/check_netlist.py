#!/usr/bin/env python3
"""Cross-check an exported KiCad netlist against the spec tables (docs/ESC_Design_Spec.md).

    kicad-cli sch export netlist --format kicadsexpr -o out.net openesc.kicad_sch
    python tools/check_netlist.py out.net

Exit code 0 = every assertion holds. This is an independent check of the generator: ERC cannot tell
whether a pin went to the *right* net, only whether the electrical rules are satisfied.
"""
import re
import sys


def parse(path):
    t = open(path, encoding="utf-8").read()
    nets, comps = {}, {}
    for blk in re.split(r"\(net\s*\(code", t)[1:]:
        m = re.search(r'\(name\s+"([^"]*)"\)', blk)
        nodes = re.findall(r'\(node\s*\(ref\s+"([^"]*)"\)\s*\(pin\s+"([^"]*)"\)', blk)
        nets[m.group(1)] = set(nodes)
    for m in re.finditer(r'\(comp\s*\(ref\s+"([^"]*)"\)\s*\(value\s+"([^"]*)"\)', t):
        comps[m.group(1)] = m.group(2)
    return nets, comps


def main(path):
    nets, comps = parse(path)
    pin2net = {}
    for n, nodes in nets.items():
        for node in nodes:
            pin2net[node] = n
    bad = []

    def expect(ref, pin, net):
        got = pin2net.get((ref, str(pin)))
        if got is None:
            # nets are prefixed with the sheet path only for local labels; globals keep their name
            bad.append("%s.%s: not connected, expected %s" % (ref, pin, net))
        elif got.lstrip("/") != net:
            bad.append("%s.%s: on %s, expected %s" % (ref, pin, got, net))

    # 3.1 FETs: pins 1=G 2=D 3=S
    fets = {101: ("G_AH", "VBAT", "PHASE_A"), 102: ("G_AL", "PHASE_A", "PGND"), 103: ("G_BH", "VBAT", "PHASE_B"),
            104: ("G_BL", "PHASE_B", "PGND"), 105: ("G_CH", "VBAT", "PHASE_C"), 106: ("G_CL", "PHASE_C", "PGND")}
    for n, (g, d, s) in fets.items():
        expect("Q%d" % n, 1, g)
        expect("Q%d" % n, 2, d)
        expect("Q%d" % n, 3, s)
    # 3.2 gate network. Diode: pin 1 = cathode (driver side), pin 2 = anode (gate side) per LCSC UF4007 symbol
    gates = [("HO_A", "G_AH"), ("LO_A", "G_AL"), ("HO_B", "G_BH"), ("LO_B", "G_BL"), ("HO_C", "G_CH"), ("LO_C", "G_CL")]
    pd = [("G_AH", "PHASE_A"), ("G_AL", "PGND"), ("G_BH", "PHASE_B"), ("G_BL", "PGND"), ("G_CH", "PHASE_C"), ("G_CL", "PGND")]
    for i, (drv, gate) in enumerate(gates):
        expect("R%d" % (101 + i), 1, drv)
        expect("R%d" % (101 + i), 2, gate)
        expect("D%d" % (101 + i), 1, drv)    # cathode at driver side
        expect("D%d" % (101 + i), 2, gate)   # anode at gate side
        expect("R%d" % (107 + i), 1, pd[i][0])
        expect("R%d" % (107 + i), 2, pd[i][1])
    # 3.3
    for c in ("C101", "C102", "C103", "C104", "C105"):
        expect(c, 1, "VBAT")
        expect(c, 2, "PGND")
    expect("D107", 2, "VBAT")   # K (LCSC P6KE33A: pin 1 = A, pin 2 = K)
    expect("D107", 1, "GND")    # A
    for p in (1, 3):
        expect("RS101", p, "PGND")
    for p in (2, 4):
        expect("RS101", p, "GND")
    expect("NT101", 1, "PGND")
    expect("NT101", 2, "ISENSE_P")
    expect("NT102", 1, "GND")
    expect("NT102", 2, "ISENSE_N")
    # 3.4 BEMF
    for ph, (rt, rb) in zip("ABC", ((113, 114), (115, 116), (117, 118))):
        expect("R%d" % rt, 1, "PHASE_" + ph)
        expect("R%d" % rt, 2, "BEMF_" + ph)
        expect("R%d" % rb, 1, "BEMF_" + ph)
        expect("R%d" % rb, 2, "GND")
    # 4.1 MCU
    mcu = {1: "MCLR", 8: "GND", 13: "+3V3", 19: "GND", 20: "VCAP", 27: "GND", 28: "+3V3",
           25: "AH_IN", 26: "AL_IN", 23: "BH_IN", 24: "BL_IN", 21: "CH_IN", 22: "CL_IN",
           5: "BEMF_A", 6: "BEMF_B", 7: "BEMF_C", 3: "ISNS_F", 4: "OA_FB", 2: "OA_OUT",
           11: "SIG_MCU", 12: "TLM", 9: "DRV_SD", 10: "LED_DRV", 14: "PGED", 15: "PGEC"}
    for p, n in mcu.items():
        expect("U201", p, n)
    # 4.2 drivers
    for i, ph in enumerate("ABC"):
        u = "U%d" % (202 + i)
        for p, n in {1: "LO_" + ph, 2: "GND", 3: "+12V", 5: "PHASE_" + ph, 6: "VB_" + ph, 7: "HO_" + ph, 9: "+3V3",
                     10: ph + "H_IN", 11: "DRV_SD", 12: ph + "L_IN", 13: "GND"}.items():
            expect(u, p, n)
        # 4.3
        expect("D%d" % (201 + i), 2, "+12V")     # anode (LCSC pin 2 = A)
        expect("D%d" % (201 + i), 1, "VB_" + ph)  # cathode
        expect("C%d" % (201 + i), 1, "VB_" + ph)
        expect("C%d" % (201 + i), 2, "PHASE_" + ph)
        expect("C%d" % (204 + i), 1, "+12V")
        expect("C%d" % (207 + i), 1, "+12V")
        expect("C%d" % (210 + i), 1, "+3V3")
    expect("R202", 1, "DRV_SD")
    expect("R202", 2, "+3V3")
    # 4.4 supplies: L7812 1=IN 2=GND 3=OUT ; LD1117 1=GND 2=OUT 3=IN
    for p, n in {1: "VBAT", 2: "GND", 3: "+12V"}.items():
        expect("U205", p, n)
    for p, n in {1: "GND", 2: "+3V3", 3: "+12V"}.items():
        expect("U206", p, n)
    expect("C216", 1, "VCAP")
    # 4.5
    pairs = {"R203": ("ISENSE_P", "ISNS_F"), "C219": ("ISNS_F", "ISENSE_N"), "R204": ("OA_OUT", "OA_FB"),
             "R205": ("OA_FB", "ISENSE_N"), "R208": ("SIG_IN", "SIG_MCU"), "R209": ("SIG_MCU", "GND"),
             "R210": ("LED_DRV", "LED_A"), "R201": ("MCLR", "+3V3")}
    for r, (a, b) in pairs.items():
        expect(r, 1, a)
        expect(r, 2, b)
    expect("LED201", 2, "LED_A")
    expect("LED201", 1, "GND")
    # J203
    for p, n in {1: "MCLR", 2: "+3V3", 3: "GND", 4: "PGED", 5: "PGEC"}.items():
        expect("J203", p, n)
    # stack-build headers (always on the schematic; Build=Stack, not fitted in the card build)
    if True:
        gate = ["GND", "LO_A", "PHASE_A", "HO_A", "GND", "LO_B", "PHASE_B", "HO_B", "GND", "LO_C", "PHASE_C", "HO_C"]
        sense = ["VBAT", "VBAT", "GND", "GND", "BEMF_A", "BEMF_B", "BEMF_C", None, "GND", "ISENSE_P", "ISENSE_N", None]
        for j, lst in (("J101", gate), ("J201", gate), ("J102", sense), ("J202", sense)):
            for i, n in enumerate(lst):
                if n is None:  # reserved pin: must be unconnected
                    got = pin2net.get((j, str(i + 1)))
                    if got is not None and not got.lstrip("/").startswith("unconnected"):
                        bad.append("%s.%d should be unconnected, is on %s" % (j, i + 1, got))
                else:
                    expect(j, i + 1, n)
    # removed in spec v0.2 (option A): none of these may exist
    for gone in ("R119", "R120", "R121", "R206", "R207", "R211", "RT101", "TP8"):
        if gone in comps:
            bad.append("%s should have been removed (spec v0.2)" % gone)
    for gone in ("BEMF_N", "VBAT_SNS", "TEMP"):
        if gone in nets:
            bad.append("net %s should not exist (spec v0.2)" % gone)
    # BOM counts (spec section 10)
    cnt = {}
    for r, v in comps.items():
        cnt.setdefault(v, 0)
        cnt[v] += 1
    print("components: %d, nets: %d" % (len(comps), len(nets)))
    for e in bad:
        print("MISMATCH:", e)
    print("%s" % ("PASS: all spec connections verified" if not bad else "FAIL: %d mismatches" % len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
