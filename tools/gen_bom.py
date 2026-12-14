#!/usr/bin/env python3
"""Export a JLCPCB/LCSC-style BOM for each variant straight from the schematic.

    python tools/gen_bom.py        ->  hardware/bom/OpenESC_<variant>_BOM_LCSC.csv

Grouped by LCSC part number and value. DNP and not-in-BOM items (mounting holes, test points, wire pads,
net ties, power flags) are excluded. Needs kicad-cli (see tools/run_checks.py for how it is found).
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_checks import CLI, HW, VARIANTS  # noqa: E402


def main():
    for v, name in VARIANTS.items():
        out = HW / "bom" / ("OpenESC_%s_BOM_LCSC.csv" % v)
        r = subprocess.run([CLI, "sch", "export", "bom", "--fields", "Value,Reference,Footprint,LCSC,${QUANTITY}",
                            "--labels", "Comment,Designator,Footprint,LCSC Part #,Qty", "--group-by", "LCSC,Value",
                            "--sort-field", "Reference", "--ref-delimiter", ",", "--ref-range-delimiter", "",
                            "--exclude-dnp", "-o", str(out), str(HW / v / (name + ".kicad_sch"))], capture_output=True, text=True)
        print(v, "->", out.name, "" if r.returncode == 0 else r.stdout + r.stderr)


if __name__ == "__main__":
    main()
