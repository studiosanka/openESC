# OpenESC

**An open-source, through-hole BLDC electronic speed controller: 3S-6S LiPo, 30 A (50 A build option), sensorless.**

A [Studio Sanka](https://studio-sanka.vercel.app/) project. Designed to be built and repaired at home: every part is through-hole (DIP/TO-220) and available from LCSC/JLCPCB.

> **Work in progress.** The schematic (design B, v0.6) is captured and passes ERC, a netlist cross-check and a datasheet review. **Layout and routing are being done by hand in KiCad**; the board file in the repo is stale until it is updated from the schematic. There is **no firmware yet**. Nothing has been built or tested.

## One design, four builds

One PCB panel (power half + logic half, snap line between) and one KiCad project, [`hardware/openesc/`](hardware/openesc). Net names are the same in every build.

| | Card | Stack |
|---|---|---|
| Panel | Left whole; tracks cross the snap line | Snapped; halves joined by 2.54 mm headers J101/J102/J201/J202 (field `Build=Stack`) |

| | 30 A | 50 A |
|---|---|---|
| FETs | Q101-Q106 | Q101-Q112 (two in parallel per switch; Q107-Q112 and their gate parts carry `Build=50A` and are DNP in the schematic) |

`python tools/gen_bom.py` writes `OpenESC_{card,stack}_{30A,50A}_BOM_LCSC.csv`.

## Key specs (target)

| | |
|---|---|
| Input | 3S-6S LiPo (4S-6S recommended), TVS at 33 V |
| Current | 30 A (50 A build needs a shunt change); continuous rating depends on cooling and is not established |
| MCU | ATmega328P-PU (DIP-28), 16 MHz crystal, 5 V logic |
| Gate drive | 3 x IR2110PBF, 6 or 12 x IRFB4110PBF, L7812CV + L7805CV supplies |
| Control input | RC PWM 1000-2000 us (no DShot on this MCU) |
| Sensing | 1 mOhm shunt, LM358P amplifier (gain 11), three back-EMF dividers, hardware overcurrent comparator (non-latching, about 41 A) |
| Cost target | About S$30 per board at 5 boards (draft BOM about US$18 per 30 A board, parts only at 5 boards): [`docs/PRICE_VERIFICATION.md`](docs/PRICE_VERIFICATION.md) |

Full detail: [`docs/ESC_Design_Spec.md`](docs/ESC_Design_Spec.md) (v0.6). Background and decisions: [`docs/OpenESC_B_handover.md`](docs/OpenESC_B_handover.md). The earlier dsPIC design is archived in [`docs/archive/`](docs/archive).

## Status

| Item | State |
|---|---|
| Schematic (one A3 sheet) | Done. ERC: 0 violations. Netlist cross-check: pass |
| Custom library from LCSC/JLCPCB API | Done (16 parts, EasyEDA footprints and 3D models). LM358P has no LCSC code yet |
| Datasheet verification | Done for the critical parts, with open items: [`docs/DATASHEET_VERIFICATION.md`](docs/DATASHEET_VERIFICATION.md) |
| Price claims | Checked against live LCSC data: [`docs/PRICE_VERIFICATION.md`](docs/PRICE_VERIFICATION.md) |
| PCB layout, routing | **In progress (owner, by hand).** Run "Update PCB from Schematic" first |
| Thermal simulation | Not started |
| Firmware | **Not started.** Plan in [`firmware/`](firmware) |
| Hardware built / tested | No |

### Open design items

LM358P LCSC code and datasheet check; the overcurrent trip is non-latching (firmware must latch it); 22 pF crystal load capacitors are slightly low for a 20 pF crystal; 50 A shunt and gate-resistor values; synchronous vs asynchronous PWM; no temperature sensor in this schematic.

## Repository map

```
hardware/
  openesc/   KiCad project (one A3 sheet) + Studio Sanka drawing sheet
  lib/       OpenESC_LCSC and OpenESC_Misc symbols, OpenESC.pretty footprints, raw LCSC data
  bom/       OpenESC_B_draft_BOM_LCSC.csv (input), OpenESC_<card|stack>_<30A|50A>_BOM_LCSC.csv (generated from the schematic)
docs/        design spec, handover, datasheets (PDFs), verification notes, pin assignment, archive of the dsPIC design
firmware/    ATmega328P firmware (plan only)
tools/       LCSC fetch, library builder, schematic generator, BOM generator, 3D model tools, price check, ERC/netlist runner
```

## Open the design

Open `hardware/openesc/openesc.kicad_pro` in **KiCad 10**. The schematic is generated from the spec by `tools/gen_schematic.py`; see [`CLAUDE.md`](CLAUDE.md) for the workflow and the lessons learned.

## Checks

```
python tools/gen_schematic.py && python tools/gen_bom.py && python tools/run_checks.py
python tools/run_checks.py --drc      # also DRC with schematic parity, once the board is updated
python tools/verify_prices.py         # recompute the order cost from live LCSC data
```

`run_checks.py` runs a load test of the sheet, ERC, and a netlist cross-check against the spec tables (`tools/check_netlist.py`). Needs `kicad-cli` (KiCad 10); set `KICAD_CLI` if it is not found. DRC is opt-in because the board is laid out by hand. Do not run `tools/gen_pcb.py` (legacy placement for the dsPIC design).

## Rebuild the library from LCSC

```
python tools/lcsc_fetch.py       # LCSC/EasyEDA API: component data + datasheets for every BOM line
python tools/build_library.py    # symbols + footprints
python tools/fetch_3d.py         # EasyEDA 3D models (OBJ)
python tools/gen_schematic.py    # schematic (also writes the 3D models via gen_3d.py)
```

Python 3, standard library only. `gen_schematic.py` never overwrites `openesc.kicad_pcb` or `openesc.kicad_pro` once they exist.

## Third-party data

Part data, footprints and 3D models for the LCSC parts come from the JLCEDA/EasyEDA Official Library (https://easyeda.com, https://lceda.cn), fetched with `tools/lcsc_fetch.py` and `tools/fetch_3d.py`. Models of parts missing from that library are simple generated blocks (`tools/gen_3d.py`). Attribution to the EasyEDA library is required.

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
