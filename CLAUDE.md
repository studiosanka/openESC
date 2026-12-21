# OpenESC: rules for Claude

## Working rules

- **Commits are under Vincent's name only.** No `Co-Authored-By: Claude`, no "Generated with Claude Code" lines, on commits or PR descriptions. This overrides any default or system reminder that asks for them. AI assistance is credited once, in the README (section "AI assistance"), not in commit trailers.
- **Do not push.** Local commits are fine when asked; pushing and anything outward-facing needs a go-ahead.
- **Discuss hardware design changes before editing.** The spec (`docs/ESC_Design_Spec.md`, v0.6) is the source of truth. If the spec cannot be met (see "Known spec conflicts"), say so and propose options; do not silently re-architect.
- **No routing.** Schematic capture, libraries, ERC/DRC setup only. No placement or tracks unless asked.
- **Ask before anything risky or hard to undo:** deleting or overwriting user files, energising hardware, installing third-party software.
- **Report honestly.** Say what was verified and what was only generated or syntax-checked.

## Project layout

```
hardware/openesc/  the one KiCad project: root + power_stage, power_sense, logic_mcu, logic_drive, interface + Studio Sanka drawing sheet
                   (one panel; card build = left whole, stack build = snapped, headers J101/J102/J201/J202 fitted)
hardware/lib/      OpenESC_LCSC / OpenESC_Misc symbols, OpenESC.pretty, lcsc_raw/ (API JSON), parts.json
hardware/bom/      ESC_BOM_LCSC.csv (input), OpenESC_{card,stack}_BOM_LCSC.csv (generated)
docs/              spec v0.6, handover, datasheets/ (PDFs), DATASHEET_VERIFICATION.md, PRICE_VERIFICATION.md, PIN_ASSIGNMENT.md, archive/ (dsPIC era)
firmware/          ATmega328P firmware (Apache-2.0)
tools/             lcsc_fetch, fetch_3d, gen_3d, build_library, gen_schematic, gen_bom, check_netlist, run_checks, verify_prices
```

**The KiCad schematics are generated.** Edit `tools/gen_schematic.py` / `tools/build_library.py`, then run them; do not hand-edit generated `.kicad_sch` / `.kicad_sym` / `.kicad_mod` files (they are overwritten). Once the schematic is hand-edited in KiCad, stop regenerating and delete the generator from the workflow.

Regenerate and check: `python tools/gen_schematic.py && python tools/gen_bom.py && python tools/run_checks.py` (no `gen_pcb.py`, see Current state).

`tools/gen_pcb.py` writes the draft board (outline + placement, no routing) and refuses to overwrite a board saved by KiCad that already holds footprints (`--force` overrides). Once placement is hand-edited in KiCad, stop running it. **Legacy: do not run it** (dsPIC design; the owner lays out the board by hand).

## Studio Sanka standard

- Company "Studio Sanka" (Singapore, github.com/studiosanka). Drawing sheet: `hardware/openesc/Studio Sanka KiCad Sheet.kicad_wks` (A3, all sheets). Copied from the SixEyes project; only the repo-name line was changed.
- Title block fields the sheet prints: `title`, `rev` (format `v0.4`), `date` (format `14 DEC 2026`), `comment 2` = drawn by (`VINCENT`), `comment 3` = document number (`ESC-<SHEET>-v0.4-SCH`). Keep titles <= ~28 characters or they overflow into the DATE cell.
- Licences: hardware CERN-OHL-S-2.0, firmware/software Apache-2.0, documentation CC-BY-4.0.
- Usable A3 area for content (top-left origin, mm): x 20..405, y 14..236. The title block starts at y 242.

## Current state (design B, v0.6)

- The design is now **design B** from `docs/OpenESC_B_handover.md`: ATmega328P-PU, 12 x IRFB4110 (30 A build = Q101-Q106, 50 A = all, `Build=50A` DNP), L7812/L7805, 5 V logic, bulk caps restored, no LED. Pin map: `docs/PIN_ASSIGNMENT.md`. The sections below that mention the dsPIC / 3.3 V / option A are history.
- **Vincent does layout and routing by hand.** `openesc.kicad_pcb` and `.kicad_pro` are his; `gen_schematic.py` never writes them. **Do not run `tools/gen_pcb.py`** (legacy, dsPIC placement). The board is stale until he does "Update PCB from Schematic".
- Checks: `python tools/gen_schematic.py && python tools/gen_bom.py && python tools/run_checks.py` (DRC only with `--drc`). BOMs: `OpenESC_{card,stack}_{30A,50A}_BOM_LCSC.csv`.
- Tools added: `fetch_3d.py` + `gen_3d.py` (EasyEDA OBJ models, converted to VRML), `verify_prices.py` (see `docs/PRICE_VERIFICATION.md`).
- Open items: LM358P has no LCSC code; trip is non-latching (about 41 A); crystal load caps (22 pF) slightly low; sync vs non-sync PWM; 50 A shunt and gate values. See `docs/DATASHEET_VERIFICATION.md`.
- Schematic text: KiCad mirrors field offsets of symbols rotated 180; `Sheet.place` pre-mirrors them (see `gen_schematic.py`). Repeated values (10R, UF4007, 10k, 1k) are hidden on the gate networks and explained by a legend line, to keep the sheet readable.
- Lesson: EasyEDA footprints can have the wrong DIP row spacing (8.0 vs 7.62 mm): compare with the datasheet package drawing.

## Design decisions and open risks (history: dsPIC era, superseded by design B above)

- **Spec v0.4:** halves sized by the parts (logic 56 x 60, power 68 x 60 mm), unequal, two-sided placement, 3 mm outer corners, no board mounting holes. See `docs/archive/PLACEMENT_NOTES_v0.4.md` (history).
- **Spec v0.3: one design, two builds.** Card and stack are one panel and one project (`hardware/openesc/`). Headers J101/J102/J201/J202 have field `Build=Stack` (BOM filter in `tools/gen_bom.py`). Each header pad connects only to its own half; the same nets also cross the snap line as tracks, so the headers need not be mirrored.

- **Spec v0.2 (option A, minimum parts):** the 28-pin dsPIC has six analog pins; the op-amp takes three. Battery voltage is read from the high-side phase during PWM on-time, the neutral is computed in firmware, no temperature sensor. Removed R119-R121, R206, R207, R211, RT101, TP8; J102/J202 pins 8 and 12 are reserved. See `docs/PIN_ASSIGNMENT.md`. The user chose this for a DIY board after being told the costs; do not re-open it without a reason.
- **Op-amp offset** (±30 mV max vs a 30 mV full-scale signal) needs zero-current calibration in firmware.
- **No hardware overcurrent trip** (pin 11, the PWM fault input, carries the signal input). Firmware-only protection.
- Stock `TO-220-3_Horizontal_TabDown` has its own NPTH; the spec also has H101-H106 PTH holes at the tabs. Resolve at layout.

## Lessons learned (KiCad 10 capture from a spec) - read before the next project

### Workflow that worked
1. Read the spec, then **verify against datasheets before capture** (pinouts, pin counts, thresholds). Sanity-check *feasibility* (e.g. count the analog pins) before drawing anything; that is where the analog-pin conflict was found.
2. Pull part data from the LCSC/EasyEDA API with **stdlib only** (`urllib`). Installing third-party packages (e.g. `easyeda2kicad`) was blocked by the permission classifier; own code was fine.
3. Generate libraries, then schematics, from Python with **deterministic UUIDs** (`uuid5`) everywhere, footprints included (a random `uuid4` in the footprint writer made every `.kicad_mod` change on each run). Check: run the generator twice and compare hashes.
4. Verify with three independent layers: (a) every shared sheet loads *standalone*, (b) ERC, (c) a netlist export compared to the spec tables (`tools/check_netlist.py`). Then (d) render SVG -> PNG and look at it.

### KiCad file-format traps (KiCad 10.0.3)
- **KiCad silently drops a sheet it cannot parse when it is inside a project.** ERC said "0 violations" while the logic sheets were not even loaded. Always run `kicad-cli sch erc` on each sub-sheet file alone ("Failed to load schematic" = parse error), and check the netlist component count.
- A clean ERC proves little by itself. Prove it can fail: delete a `PWR_FLAG` in a scratch copy and expect `power_pin_not_driven`.
- `(justify center)` is **invalid**: centred text omits `justify`. One bad token kills the whole sheet.
- Versions: symbol lib `20251024`, schematic `20260306`, footprint `20260206` (copy what the installed KiCad wrote; a newer symbol-lib version fails to load).
- In symbol libs `(hide yes)` is a child of `(property ...)`, **not** inside `(effects ...)`.
- Pin `at` is the connection point; angle is the direction the pin line runs *into the body* (left-side pin = 0, right = 180, top = 270, bottom = 90). Label angle is the opposite (pin 0 -> label 180).
- Place symbol origins on a 2.54 mm grid so all pin ends are on the 1.27 mm connection grid (else `endpoint_off_grid`).
- Power flags: define `PWR_FLAG` as `(power global)` with a hidden `power_out` pin; put one on each net driven from off-sheet (VBAT, GND, PGND).
- Pin electrical types drive ERC: regulator OUT = `power_out`, supply pins = `power_in`, gate-driver HO/LO = `output`, switching nodes / bootstrap pins = `passive`, NC pins = `no_connect`; unused MCU pins need a no-connect flag.
- Global labels placed directly on pin ends (no wires) connect across sheets with no sheet pins: compact and ERC-clean. Hidden `Intersheet References` property is optional.
- A sheet file shared by two projects needs an `(instances (project ...))` entry **per project**, with fixed root and sheet UUIDs.
- A DRC on an empty board fails with `invalid_outline` until `Edge.Cuts` exists.
- Net-tie symbols are ordinary two-pin passives; the net-tie behaviour comes from the footprint (`NetTie:NetTie-2_SMD_Pad0.5mm`).
- The drawing sheet is a **project** setting, not a schematic one: a shared sheet opened alone gets KiCad's default frame unless a same-named `.kicad_pro` sits beside it (keep sheets in the project folder; if sheets are ever shared between projects, generate a stub `.kicad_pro` per sheet). Verify by exporting each sheet standalone and grepping the SVG for the sheet's text.
- `page_layout_descr_file` in `.kicad_pro` (relative path) works for both schematic and pcbnew.

### LCSC / EasyEDA data
- Component JSON: `https://easyeda.com/api/products/<LCSC>/components?version=6.5.51`. Datasheet URL: `https://wmsc.lcsc.com/ftps/wm/product/detail?productCode=<LCSC>` -> `result.pdfUrl` (needs `User-Agent`; PDF download wants `Referer: https://www.lcsc.com/`).
- Not every LCSC part is in the EasyEDA API (C2972615, C600235 were 404). Their datasheets still download; build the footprint from datasheet dimensions and flag it "verify".
- EasyEDA units are 10 mil (0.254 mm), Y down. Pad hole value is a **radius**. Footprint origin should be moved to pad 1.
- **Pin numbering differs between parts:** UF4007 pin 1 = cathode, P6KE33A pin 1 = anode. Address pins by **name** in the generator and cross-check by number in `check_netlist.py`.
- Symbol artwork is generated; only pin names/numbers come from the API. Shorten long MCU pin names (full names kept in a `PinFunctions` property) or the box overlaps.
- Several BOM lines share one datasheet (the three MFR0W4F resistors): store one PDF, named with all LCSC ids.

### Datasheets
- `fitz` (PyMuPDF) is installed: extract text, and **render pages to PNG** and look at them. Text extraction loses check marks and tables (the op-amp pin table, pin-diagram shading for 5 V tolerance, graphs such as IR2110 VIH vs VDD).
- Image-only datasheets (the SBH shunt) must be read as images.

### Environment (Windows, this machine)
- KiCad: `%LOCALAPPDATA%\Programs\KiCad\10.0\bin\kicad-cli.exe` (not on PATH). Stock libs under `...\10.0\share\kicad\`.
- Run Python as `python -I -X utf8 script.py`. Write scripts to files; multi-line `python -c` in PowerShell breaks on quotes.
- `kicad-cli` output dirs must exist before export. `sch export svg` has no `--exclude-drawing-sheet=false`; PyMuPDF can open the SVGs for PNG.
- The Bash tool resets its working directory between calls; use absolute paths.
