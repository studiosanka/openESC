# OpenESC

**An open-source, through-hole BLDC electronic speed controller: 3S-6S LiPo, 30 A continuous, sensorless, bidirectional.**

A [Studio Sanka](https://studio-sanka.vercel.app/) project. Designed to be built and repaired at home: every part is through-hole and available from LCSC/JLCPCB.

> **Work in progress.** Schematic capture is done and passes ERC and the spec cross-check. There is a **draft placement only** (no routing, see [`docs/PLACEMENT_NOTES.md`](docs/PLACEMENT_NOTES.md)) and **no firmware yet**. Nothing has been built or tested. The sensing was cut to a minimum-parts design (below); its trade-offs need a bench check before layout is trusted.

## One design, two builds

One PCB panel (~60 x 125 mm: a 60 x 60 mm power half, a 60 x 60 mm logic half, a snap line between them) and one KiCad project, [`hardware/openesc/`](hardware/openesc). Net names are the same in both builds.

| | Card build | Stack build |
|---|---|---|
| What you do | Leave the panel whole | Snap the panel at the break line |
| Construction | One flat board; tracks cross the snap line | Power board + logic board joined by 2.54 mm headers (J101/J102/J201/J202, fitted) |
| Size | 60 x 125 mm | 60 x 55 mm (logic) and 60 x 67 mm (power) |
| Use | Thinnest, many ESCs on a shared cold plate | Field repair: swap the power board |

The headers carry the field `Build = Stack`, so `tools/gen_bom.py` writes a card BOM without them and a stack BOM with them.

## Key specs (target)

| | |
|---|---|
| Input | 3S-6S LiPo (4S-6S recommended), 28 V absolute max |
| Current | 30 A continuous with an aluminium plate, 40 A burst for 5 s |
| MCU | dsPIC33EP64MC202-E/SP (SPDIP-28), 70 MIPS |
| Gate drive | 3 x IR2110, 6 x IRFB3206PBF |
| Control input | RC PWM 1000-2000 µs, DShot300/600 |
| Sensing | Low-side 1 mΩ shunt + on-chip op-amp, three back-EMF dividers. Battery voltage and neutral are derived in firmware; no temperature sensor |

Full detail: [`docs/ESC_Design_Spec.md`](docs/ESC_Design_Spec.md) (v0.4).

## Status

| Item | State |
|---|---|
| Schematic (both builds) | Done. ERC: 0 violations. Spec cross-check: pass |
| Custom library from LCSC/JLCPCB API | Done (15 BOM parts + generic symbols). 2 footprints built from datasheets, **verify** |
| Datasheet verification | Done for the critical parts: [`docs/DATASHEET_VERIFICATION.md`](docs/DATASHEET_VERIFICATION.md) |
| PCB layout, routing | **Not started.** Boards have 4 layers, outline placeholder and DRC rules only |
| Thermal simulation | Not started |
| Firmware | **Not started.** Plan in [`firmware/`](firmware) |
| Hardware built / tested | No |

### Design decision: minimum-parts sensing (spec v0.2)

The 28-pin MCU has only six analog inputs, three of which the on-chip op-amp uses. Instead of adding parts, v0.2 derives the rest in firmware: battery voltage from the high-side phase divider during PWM on-time, the neutral from the three phase samples, and no temperature sensor. That removed 8 parts and added none. Costs: no battery reading with the drivers off or at very low duty, no over-temperature protection, and **no hardware overcurrent trip** (protection is firmware-only). Details and the alternatives considered: [`docs/PIN_ASSIGNMENT.md`](docs/PIN_ASSIGNMENT.md).

### Open risk: current-sense offset

The on-chip op-amp offset is ±30 mV max, equal to the 30 mV full-scale shunt signal. Firmware must calibrate zero current at start-up.

## Repository map

```
hardware/
  openesc/   KiCad project (all sheets) + Studio Sanka drawing sheet
  lib/       OpenESC_LCSC and OpenESC_Misc symbols, OpenESC.pretty footprints, raw LCSC data
  bom/       ESC_BOM_LCSC.csv (input), OpenESC_<card|stack>_BOM_LCSC.csv (generated from the schematic)
docs/        design spec, datasheets (PDFs), verification notes, pin assignment
firmware/    dsPIC firmware (plan only)
tools/       library builder, schematic generator, ERC/DRC runner
```

## Open the design

Open `hardware/openesc/openesc.kicad_pro` in **KiCad 10**. The schematic is generated from the spec by `tools/gen_schematic.py`; see [`CLAUDE.md`](CLAUDE.md) for the workflow and the lessons learned.

## ERC and DRC

```
python tools/run_checks.py            # reports in reports/
python tools/run_checks.py --parity   # also schematic <-> PCB parity (fails until the PCB is populated)
```

It runs: a load test of every shared sheet, ERC, a netlist cross-check against the spec tables (`tools/check_netlist.py`), and DRC with the project rules (`*.kicad_dru`: 0.5 mm power clearance on outer layers, 0.3 mm inner, via 0.3/0.6 mm, 0.5 mm gate traces, <= 0.25 mm sense traces). Needs `kicad-cli` (KiCad 10); set `KICAD_CLI` if it is not found.

## Rebuild the library from LCSC

```
python tools/lcsc_fetch.py       # LCSC/EasyEDA API: component data + datasheets for every BOM line
python tools/build_library.py    # symbols + footprints
python tools/gen_schematic.py    # schematics + projects
```

Python 3, standard library only.

## Third-party data

Part data, footprints and 3D models for the LCSC parts come from the JLCEDA/EasyEDA Official Library (https://easyeda.com, https://lceda.cn), fetched with `tools/lcsc_fetch.py` and `tools/fetch_3d.py`. The 3D models of the two parts that are not in that library (the 470 uF-class electrolytic and the 100 nF ceramic) and any other missing ones are simple generated blocks (`tools/gen_3d.py`).

## AI assistance

This project was built with AI assistance. The schematic generator, library tooling, check scripts and the first drafts of the notes in `docs/` were written with **Claude** (Anthropic) running in Claude Code, under direction and review by Vincent Santosa. Pin functions and ratings were checked against the datasheets in `docs/datasheets/`, but a human should still review everything before building. Commits carry no AI co-author trailer; credit is given here instead.

## Licences

| Files | Licence |
|---|---|
| Hardware design files (`hardware/`) | [CERN-OHL-S-2.0](hardware/LICENSE) |
| Firmware and software (`firmware/`, `tools/`) | [Apache-2.0](LICENSE) |
| Documentation (`docs/`) | [CC-BY-4.0](docs/LICENSE) |

The KiCad library in `hardware/lib/` contains symbols and footprints converted from third-party (LCSC/EasyEDA) data. They are not covered by the licences above; see [CONTRIBUTING.md](CONTRIBUTING.md). Datasheets in `docs/datasheets/` belong to their manufacturers.

(c) 2026 Studio Sanka. Singapore. [github.com/studiosanka](https://github.com/studiosanka)
