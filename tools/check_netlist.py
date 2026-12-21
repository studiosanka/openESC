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

    # --- power stage. FET pins 1=G 2=D 3=S. Q101-Q106 = 30 A set, Q107-Q112 = 50 A option (same nets, own gate network)
    phases = "ABC"
    for opt in (0, 1):
        for i, ph in enumerate(phases):
            for hi in (True, False):
                n = 101 + 2 * i + (0 if hi else 1) + 6 * opt
                gate = "G_%s%s%s" % (ph, "H" if hi else "L", "2" if opt else "")
                expect("Q%d" % n, 1, gate)
                expect("Q%d" % n, 2, "VBAT" if hi else "PHASE_" + ph)
                expect("Q%d" % n, 3, ("PHASE_" + ph) if hi else "PGND")
                drv = ("HO_" if hi else "LO_") + ph
                rg = (101 + 2 * i + (0 if hi else 1)) if not opt else (130 + 2 * i + (0 if hi else 1))
                dd = (101 + 2 * i + (0 if hi else 1)) if not opt else (110 + 2 * i + (0 if hi else 1))
                expect("R%d" % rg, 1, drv)
                expect("R%d" % rg, 2, gate)
                expect("D%d" % dd, 1, drv)      # UF4007 pin 1 = cathode, at the driver side
                expect("D%d" % dd, 2, gate)     # pin 2 = anode, at the gate side
                if not opt:
                    rp = 107 + 2 * i + (0 if hi else 1)
                    expect("R%d" % rp, 1, gate)
                    expect("R%d" % rp, 2, ("PHASE_" + ph) if hi else "PGND")
                # tab bolt follows the tab net (drain)
                expect("H%d" % n, 1, "VBAT" if hi else "PHASE_" + ph)
    for i, ph in enumerate(phases):      # back-EMF dividers 10k / 1k
        expect("R%d" % (113 + 2 * i), 1, "PHASE_" + ph)
        expect("R%d" % (113 + 2 * i), 2, "BEMF_" + ph)
        expect("R%d" % (114 + 2 * i), 1, "BEMF_" + ph)
        expect("R%d" % (114 + 2 * i), 2, "GND")
        expect("TP%d" % (4 + i), 1, "PHASE_" + ph)
    # --- DC bus: electrolytic pin 1 = +
    for c in ("C101", "C102", "C103", "C104", "C105"):
        expect(c, 1, "VBAT")
        expect(c, 2, "PGND")
    expect("D107", 2, "VBAT")   # P6KE33A: pin 1 = A, pin 2 = K
    expect("D107", 1, "GND")
    for p_, n_ in {1: "PGND", 3: "PGND", 2: "GND", 4: "GND"}.items():
        expect("RS101", p_, n_)
    expect("NT101", 1, "PGND")
    expect("NT101", 2, "ISENSE_P")
    expect("NT102", 1, "GND")
    expect("NT102", 2, "ISENSE_N")
    for ref, net in (("P101", "VBAT"), ("P102", "GND"), ("P103", "PHASE_A"), ("P104", "PHASE_B"), ("P105", "PHASE_C")):
        expect(ref, 1, net)
    # --- MCU ATmega328P-PU (docs/PIN_ASSIGNMENT.md)
    mcu = {1: "RESET", 3: "TLM", 4: "SIG_MCU", 5: "CL_IN", 6: "SD_MCU", 7: "+5V", 8: "GND", 9: "XTAL1", 10: "XTAL2",
           11: "AL_IN", 12: "AH_IN", 13: "TRIP", 15: "BH_IN", 16: "BL_IN", 17: "CH_IN", 18: "MISO", 19: "SCK", 20: "AVCC",
           21: "AREF", 22: "GND", 23: "BEMF_A", 24: "BEMF_B", 25: "BEMF_C", 26: "OA_OUT"}
    for p_, n_ in mcu.items():
        expect("U201", p_, n_)
    for p_ in (2, 14, 27, 28):          # unused pins: must be unconnected
        got = pin2net.get(("U201", str(p_)))
        if got is not None and not got.lstrip("/").startswith("unconnected"):
            bad.append("U201.%d should be unconnected, is on %s" % (p_, got))
    expect("R201", 1, "RESET")
    expect("R201", 2, "+5V")
    expect("Y201", 1, "XTAL1")
    expect("Y201", 2, "XTAL2")
    expect("C220", 1, "XTAL1")
    expect("C220", 2, "GND")
    expect("C221", 1, "XTAL2")
    expect("C221", 2, "GND")
    expect("C217", 1, "+5V")
    expect("C217", 2, "GND")
    expect("C218", 1, "AVCC")
    expect("C218", 2, "GND")
    expect("R218", 1, "+5V")      # AVCC through a 10 R / 100 nF low-pass (ATmega datasheet 1.1.7)
    expect("R218", 2, "AVCC")
    expect("C219", 1, "AREF")
    expect("C219", 2, "GND")
    expect("R208", 1, "SIG_IN")
    expect("R208", 2, "SIG_MCU")
    expect("R209", 1, "SIG_MCU")
    expect("R209", 2, "GND")
    for ref, net in (("P201", "SIG_IN"), ("P202", "GND"), ("P203", "TLM")):
        expect(ref, 1, net)
    # ICSP 1x6: MISO, +5V, SCK, MOSI (= CH_IN), RESET, GND
    for p_, n_ in {1: "MISO", 2: "+5V", 3: "SCK", 4: "CH_IN", 5: "RESET", 6: "GND"}.items():
        expect("J203", p_, n_)
    # --- IR2110 drivers: 1 LO, 2 COM, 3 VCC, 5 VS, 6 VB, 7 HO, 9 VDD, 10 HIN, 11 SD, 12 LIN, 13 VSS
    for i, ph in enumerate(phases):
        u = "U%d" % (202 + i)
        for p_, n_ in {1: "LO_" + ph, 2: "GND", 3: "+12V", 5: "PHASE_" + ph, 7: "HO_" + ph, 9: "+5V",
                       10: ph + "H_IN", 11: "DRV_SD", 12: ph + "L_IN", 13: "GND"}.items():
            expect(u, p_, n_)
        got = pin2net.get((u, "6"))
        if got is None or not got.lstrip("/").startswith("VB_"):
            bad.append("%s.6 (VB) should be on VB_%s, is on %s" % (u, ph, got))
        # bootstrap: C pin 1 (+) at VB, pin 2 at VS; diode UF4007 anode (pin 2) on +12V, cathode (pin 1) at VB
        expect("C%d" % (201 + i), 1, "VB_" + ph)
        expect("C%d" % (201 + i), 2, "PHASE_" + ph)
        expect("D%d" % (201 + i), 1, "VB_" + ph)
        expect("D%d" % (201 + i), 2, "+12V")
        expect("C%d" % (204 + i), 1, "+12V")
        expect("C%d" % (204 + i), 2, "GND")
        expect("C%d" % (207 + i), 1, "+12V")
        expect("C%d" % (207 + i), 2, "GND")
        expect("C%d" % (210 + i), 1, "+5V")
        expect("C%d" % (210 + i), 2, "GND")
        expect("R%d" % (212 + 2 * i), 1, ph + "H_IN")      # HIN pull-down
        expect("R%d" % (212 + 2 * i), 2, "GND")
        expect("R%d" % (213 + 2 * i), 1, ph + "L_IN")      # LIN pull-down
        expect("R%d" % (213 + 2 * i), 2, "GND")
    # --- supplies: 7812 and 7805 pins 1 IN, 2 GND, 3 OUT
    for p_, n_ in {1: "VBAT", 2: "GND", 3: "+12V"}.items():
        expect("U205", p_, n_)
    for p_, n_ in {1: "+12V", 2: "GND", 3: "+5V"}.items():
        expect("U206", p_, n_)
    for ref, net in (("C213", "VBAT"), ("C214", "+12V"), ("C215", "+5V")):
        expect(ref, 1, net)
        expect(ref, 2, "GND")
    # --- shunt amplifier + trip + SD logic. LM358P: 1 OUTA 2 -A 3 +A 4 GND 5 +B 6 -B 7 OUTB 8 V+
    for p_, n_ in {1: "OA_OUT", 2: "OA_FB", 3: "ISNS_F", 4: "GND", 5: "OA_OUT", 6: "TRIP_REF", 7: "TRIP", 8: "+5V"}.items():
        expect("U207", p_, n_)
    pairs = {"R203": ("ISENSE_P", "ISNS_F"), "C222": ("ISNS_F", "ISENSE_N"), "R204": ("OA_OUT", "OA_FB"),
             "R205": ("OA_FB", "ISENSE_N"), "R206": ("+5V", "TRIP_REF"), "R207": ("TRIP_REF", "GND"),
             "R210": ("+5V", "TRIP"), "C223": ("+5V", "GND"), "R202": ("DRV_SD", "GND"), "R211": ("+5V", "SD_MCU"),
             "D116": ("DRV_SD", "TRIP"), "D117": ("DRV_SD", "SD_MCU")}   # UF4007: pin 1 = cathode, pin 2 = anode
    for r, (a_, b_) in pairs.items():
        expect(r, 1, a_)
        expect(r, 2, b_)
    # --- stack-build headers (Build=Stack)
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
    # --- parts that must no longer exist (design B), and nets that must not exist
    for gone in ("LED201", "R209A", "C216"):
        if gone in comps:
            bad.append("%s should not exist in design B" % gone)
    for net in ("+3V3", "VCAP", "MCLR", "PGED", "PGEC", "LED_DRV"):
        if net in nets:
            bad.append("net %s is a dsPIC-era net and should not exist (design B)" % net)
    # --- build fields: expected counts
    expect_n = {"FETs": sum(1 for c in comps if re.fullmatch(r"Q1\d\d", c))}
    if expect_n["FETs"] != 12:
        bad.append("expected 12 FET footprints, found %d" % expect_n["FETs"])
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
