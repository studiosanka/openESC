#!/usr/bin/env python3
"""Run ERC, the spec netlist cross-check and DRC for the OpenESC project.

    python tools/run_checks.py                 # reports in reports/
    python tools/run_checks.py --drc           # also DRC with schematic parity on the hand-laid board

Needs KiCad 10 (kicad-cli). The path is taken from $KICAD_CLI, then PATH, then the usual Windows install locations.
Exit code is non-zero if ERC reports any error or warning, the netlist cross-check fails, or DRC reports violations.
Nothing here modifies the design.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HW = ROOT / "hardware"
OUT = ROOT / "reports"
NAME = "openesc"
PRJ = HW / "openesc"
SHARED = [NAME]


def find_cli():
    cands = [os.environ.get("KICAD_CLI"), shutil.which("kicad-cli")]
    for base in (os.environ.get("LOCALAPPDATA", "") + r"\Programs\KiCad", r"C:\Program Files\KiCad"):
        cands += [str(p) for p in Path(base).glob("*/bin/kicad-cli.exe")] if Path(base).exists() else []
    for c in cands:
        if c and Path(c).exists():
            return c
    sys.exit("kicad-cli not found: set KICAD_CLI")


CLI = find_cli()


def run(*args):
    r = subprocess.run([CLI, *args], capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr)


def summarise(report, label):
    d = json.loads(Path(report).read_text(encoding="utf-8"))
    items = []
    for sh in d.get("sheets", []):
        for v in sh.get("violations", []):
            items.append((sh.get("path", "/"), v))
    for key in ("violations", "schematic_parity"):
        for v in d.get(key, []):
            items.append(("pcb", v))
    unc = len(d.get("unconnected_items", []))
    if unc:
        print("   (info) %d unconnected items: routing not started, not counted" % unc)
    for path, v in items[:40]:
        print("   %-8s %-22s %s  %s" % (v["severity"], v["type"], path,
                                       "; ".join(i.get("description", "")[:60] for i in v.get("items", [])[:2])))
    print("   %s: %d violation(s)" % (label, len(items)))
    return len(items)


def main():
    OUT.mkdir(exist_ok=True)
    fails = 0
    # the sheet must load (KiCad silently drops a sheet it cannot parse when it is inside a hierarchy)
    print("== schematic load check")
    for s in SHARED:
        rc, out = run("sch", "erc", "--format", "json", "-o", str(OUT / "_load.json"), str(PRJ / (s + ".kicad_sch")))
        ok = "Failed to load" not in out
        print("   %-12s %s" % (s, "ok" if ok else "FAILED TO LOAD"))
        fails += 0 if ok else 1
    (OUT / "_load.json").unlink(missing_ok=True)
    if True:  # single project
        name = NAME
        d = PRJ
        v = "openesc"
        print("\n== %s: ERC" % v)
        rpt = OUT / ("erc_%s.json" % v)
        run("sch", "erc", "--severity-all", "--format", "json", "-o", str(rpt), str(d / (name + ".kicad_sch")))
        run("sch", "erc", "--severity-all", "-o", str(OUT / ("erc_%s.rpt" % v)), str(d / (name + ".kicad_sch")))
        fails += summarise(rpt, "ERC")
        print("== %s: netlist vs spec" % v)
        net = OUT / ("%s.net" % name)
        run("sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(net), str(d / (name + ".kicad_sch")))
        r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(ROOT / "tools" / "check_netlist.py"), str(net)], capture_output=True, text=True)
        print("   " + r.stdout.strip().replace("\n", "\n   "))
        fails += 1 if r.returncode else 0
        if "--drc" not in sys.argv:
            print("== %s: DRC skipped (the board is laid out by hand; run with --drc after 'Update PCB from Schematic')" % v)
            print("\n%s" % ("ALL CHECKS PASSED" if not fails else "CHECKS FAILED (%d)" % fails))
            return 1 if fails else 0
        print("== %s: DRC" % v)
        rpt = OUT / ("drc_%s.json" % v)
        cmd = ["pcb", "drc", "--severity-all", "--format", "json", "-o", str(rpt)]
        cmd.append("--schematic-parity")
        run(*cmd, str(d / (name + ".kicad_pcb")))
        run("pcb", "drc", "--severity-all", "-o", str(OUT / ("drc_%s.rpt" % v)), str(d / (name + ".kicad_pcb")))
        fails += summarise(rpt, "DRC")
    print("\n%s" % ("ALL CHECKS PASSED" if not fails else "CHECKS FAILED (%d)" % fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
