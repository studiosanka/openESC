#!/usr/bin/env python3
"""Export JLCPCB/LCSC-style BOMs for the two builds straight from the schematic.

    python tools/gen_bom.py   ->  hardware/bom/OpenESC_{card,stack}_{30A,50A}_BOM_LCSC.csv

card = panel left whole, stack = panel snapped with headers J101/J102/J201/J202 fitted (field Build=Stack);
30A = Q101-Q106, 50A = also the second FET of every switch (Q107-Q112, R130-R135, D110-D115, H107-H112; field
Build=50A, marked DNP in the schematic). Grouped by LCSC part
number, value and footprint. DNP and not-in-BOM items (mounting holes, test points, wire pads, net ties, power
flags) are excluded. Needs kicad-cli (see tools/run_checks.py for how it is found).
"""
import csv
import io
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_checks import CLI, HW, NAME, PRJ  # noqa: E402


def refkey(r):
    m = re.match(r"([A-Za-z]+)(\d+)", r)
    return (m.group(1), int(m.group(2))) if m else (r, 0)


def main():
    tmp = HW / "bom" / "_all.csv"
    r = subprocess.run([CLI, "sch", "export", "bom", "--fields", "Reference,Value,Footprint,LCSC,Build",
                        "--labels", "Reference,Value,Footprint,LCSC,Build", "-o", str(tmp),
                        str(PRJ / (NAME + ".kicad_sch"))], capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stdout + r.stderr)
    rows = list(csv.DictReader(io.StringIO(tmp.read_text(encoding="utf-8-sig"))))
    tmp.unlink()
    for pkg in ("card", "stack"):
        for amps in ("30A", "50A"):
            build = "%s_%s" % (pkg, amps)
            groups = {}
            for row in rows:
                tag = row["Build"].strip().lower()
                if tag == "stack" and pkg == "card":
                    continue
                if tag == "50a" and amps == "30A":
                    continue
                groups.setdefault((row["LCSC"], row["Value"], row["Footprint"]), []).append(row["Reference"])
            out = HW / "bom" / ("OpenESC_%s_BOM_LCSC.csv" % build)
            with open(out, "w", encoding="utf-8", newline="") as fh:
                w = csv.writer(fh, quoting=csv.QUOTE_ALL, lineterminator="\n")
                w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #", "Qty"])
                for (lcsc, val, fp), refs in sorted(groups.items(), key=lambda kv: min(refkey(x) for x in kv[1])):
                    refs.sort(key=refkey)
                    w.writerow([val, ",".join(refs), fp, lcsc, len(refs)])
            print(build, "->", out.name, "(%d parts)" % sum(len(g) for g in groups.values()))


if __name__ == "__main__":
    main()
