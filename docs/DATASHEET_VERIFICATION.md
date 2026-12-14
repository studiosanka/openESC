# Datasheet verification

Checked 2026-12-14 against the PDFs in [`datasheets/`](datasheets/). "Seen" means read from the datasheet text or a rendered page; "not checked" means I did not read it and it still needs a person to look. Nothing here replaces a design review.

## Result in one table

| Part | Check | Result |
|---|---|---|
| dsPIC33EP64MC202 (SPDIP-28) | All 28 pin numbers/functions (p5 pin diagram) | **Match** the spec §4.1 and the LCSC symbol |
| | 5 V tolerant pins (dark squares, p5) | Pins 1, 11, 14, 15, 17, 18, 21-26. `SIG_MCU` on pin 11 (RB4/RP36, remappable, non-analog) **meets** the spec rule |
| | ICSP pair | PGED2/PGEC2 = pins 14/15, digital, not shared with analog **ok** |
| | Analog inputs on 28-pin | **Only six (AN0-AN5)**, p1. The original spec needed more; resolved in v0.2, see [PIN_ASSIGNMENT.md](PIN_ASSIGNMENT.md) |
| | Op-amps on 28-pin | OA1 and OA2 available, OA3 not (p357). Inputs: CxIN1+ non-inverting, CxIN1- inverting, OAxOUT/ANx output (Fig 25-1) |
| | Op-amp common-mode range | AVSS to AVDD (CM40, p462): a ground-referenced low-side shunt is **ok** |
| | **Op-amp offset** | **±30 mV max, ±5 mV typ (CM42)**. Full-scale shunt signal is 30 mV. Gain 11 turns max offset into ±330 mV = ±30 A. **Needs zero-current calibration in firmware** and is a risk to the current limit |
| | Op-amp external gain network | Datasheet note 8: R1 ≤ 2 kΩ and gain ≥ 4. R205 = 1 kΩ, gain 11: **within** the note |
| | Supply / speed | 3.0-3.6 V, 70 MIPS to 85 °C (Table 30-1) **ok** |
| | VCAP capacitor value/ESR, MCLR circuit, AVDD filtering | **Not checked** |
| IR2110 (PDIP-14) | Lead assignments (p5 figure) | 1 LO, 2 COM, 3 VCC, 4 NC, 5 VS, 6 VB, 7 HO, 8 NC, 9 VDD, 10 HIN, 11 SD, 12 LIN, 13 VSS, 14 NC: **match** spec §4.2 |
| | 3.3 V logic | Datasheet lists "3.3 V logic compatible", logic supply 3.3-20 V (p1). Logic-1 threshold max ≈ 2.1 V at VDD = 3.3 V (Fig 12B, read from graph) **ok** for a 3.3 V MCU |
| | Gate-drive supply | 10-20 V (p1). 3S input drops 7812 out, so +12V sags to ~10 V: at the lower limit (spec §1 already warns) |
| | Bootstrap circuit | Typical connection (p1): diode VCC to VB, capacitor VB-VS, gate resistors **matches** spec §4.3. UVLO thresholds not read |
| IRFB3206PBF | Pinout (p1) | G, D, S = pins 1, 2, 3 (TO-220AB) **match** |
| | Ratings | VDSS 60 V, RDS(on) 2.4 mΩ typ / 3.0 mΩ max, VGS ±20 V, RθJC 0.50, RθCS 0.50 K/W. Spec §7.2 hand-calc values **consistent** |
| L7812CV | Pins (p4 figure, top view) | Figure labels INPUT / GROUND / OUTPUT; no pin numbers printed. Standard 1-IN, 2-GND, 3-OUT and the LCSC symbol agree |
| | Input rating | 35 V DC for 12 V output (Table 1). 6S full = 25.2 V **ok** |
| | Capacitor values | **Not checked** |
| LD1117V33 | Pinout | 1 GND, 2 OUT, 3 IN per LCSC symbol (**differs from 7812**, as the spec warns). Datasheet pin figure not separately checked |
| | Input rating | **15 V max** (Table 1). Fed from +12V: **ok**, but only 3 V margin: a 7812 overshoot or +12V transient matters |
| | Stability | "10 µF minimum capacitor is needed for stability" (p1). ESR window **not checked**: a ceramic C215 may oscillate (spec §11 already lists this) |
| P6KE33A | Ratings | VRWM 28.2 V, VBR 31.4-34.7 V, VC 45.7 V at 13.2 A. Clamp is below the FET 60 V rating **ok**. 6S full 25.2 V < 28.2 V **ok** |
| SBH-M-R001F shunt | Construction | Two-terminal U-shaped strap, two prongs per leg (T 1.3, C 5.3, P 1.8, W 8.3 mm). 1 mΩ (M type): 3 W at 70 °C, derates to 0 at 170 °C. The 4 LCSC pads are 2 per terminal. Matches spec §3.3 "1 mΩ 3 W" |
| | Kelvin taps | Taps are formed in the layout (NT101/NT102), pad pairs of one leg are the same node |
| EKY-500ETD471MJ30S | Footprint | **No EasyEDA data.** Footprint (D10, 5.0 mm pitch) built from the series sheet: **verify** |
| C322C104K5R5TA7301 | Footprint | **No EasyEDA data.** 5.08 mm spacing confirmed; body outline uses the series maximum L/T: **verify** |
| CD1H106KC9IER2F100 | Lead spacing | 5.08 mm ±0.8 (datasheet) matches the converted footprint |
| UF4007, XL-302SURD, MFR0W4F resistors | Pin names/numbers from LCSC only; datasheets stored, **not checked** in detail |

## Spec corrections found by this review

1. **Analog pin budget:** the 28-pin MCU cannot serve BEMF_A/B/C + BEMF_N + VBAT_SNS + TEMP + the op-amp. **Resolved in spec v0.2** by deriving VBAT and the neutral in firmware and dropping temperature sensing (`PIN_ASSIGNMENT.md`).
2. **Op-amp offset** ±30 mV is as large as the full-scale signal. **Open:** firmware zero calibration; consider a higher gain or a larger shunt.
3. Diode and capacitor pin numbering differs per part (UF4007 pin 1 = cathode, P6KE33A pin 1 = anode). Net names, not pin numbers, are the contract.

## Library provenance

Symbols and footprints come from the LCSC/EasyEDA API (`tools/lcsc_fetch.py`, `tools/build_library.py`). They are third-party data and are not covered by this repo's licence (see CONTRIBUTING.md). Two footprints are generated from datasheet dimensions and are marked in their description. 3D models are not included.
