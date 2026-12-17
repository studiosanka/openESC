# Open-Source Through-Hole BLDC ESC — Design Spec v0.3

Status: schematic captured, layout not started
Date: 2026-12-17

**Revision 0.3 (2026-12-17): one design, two builds.** The Card and Stack variants are now one PCB panel and one KiCad project. Left whole it is the card; snapped at the break line it is the stack. See §0.

**Revision 0.2 (2026-12-14): minimum-parts sensing.** Battery voltage, virtual neutral and FET temperature are no longer measured by dedicated circuits (the 28-pin MCU has only six analog pins). See §12 and `docs/PIN_ASSIGNMENT.md`.

---

## 0. Scope and builds

One schematic, two sections: **Power** (designators 1xx) and **Logic** (designators 2xx). One PCB panel, about 60 × 125 mm: a 60 × 60 mm power half and a 60 × 60 mm logic half with a snap line between them. The same fabricated panel gives two builds:

| | Card build (panel left whole) | Stack build (panel snapped) |
|---|---|---|
| Construction | One flat board; power and logic halves joined by the tracks that cross the snap line | Two 60 × 60 mm boards (power, logic) mated with 2.54 mm DuPont headers |
| Outline | ~60 × 125 mm | 60 × 60 mm per board |
| Height (target) | ~14 mm + thermal pad + plate | ~28 mm + thermal pad + plate |
| Interface | Tracks across the snap line; J101/J102/J201/J202 not fitted | J101↔J201 (gate), J102↔J202 (sense/power) fitted; crossing tracks are cut by the snap |
| Use case | Many ESCs side by side on a shared cold plate; thinnest | Field repair: swap the power board if a FET dies |

**How the two builds share one layout.** Every net that crosses the snap line (§5) goes two ways on the board: as a track straight across the line, and to its pad on the header footprint of its own half. The headers are unpopulated in the card build. In the stack build the snap cuts the crossing tracks and leaves short stubs. Because the headers are wired to their own half only, the two header rows do **not** need to be mirror images of each other; they only need to be at the same position on their own 60 × 60 mm board (see §5).

KiCad structure: one project (`hardware/openesc/`) with hierarchical sheets for power stage, power sense, logic MCU, logic gate drive and the interface headers. The headers carry the field `Build = Stack`; the BOM generator drops them from the card BOM.

---|---|---|
| Construction | One flat board; power and logic sections side by side, joined by traces | One panel with a snap-off line → power board + logic board, mated with 2.54 mm DuPont headers |
| Outline (target) | ~60 × 110 mm | 60 × 60 mm per board (panel ~60 × 125 mm) |
| Height (target) | ~14 mm + thermal pad + plate | ~28 mm + thermal pad + plate |
| Interface | Direct nets (no J101/J102/J201/J202) | J101↔J201 (gate), J102↔J202 (sense/power) |
| Use case | Many ESCs side by side on a shared cold plate; thinnest | Field repair: swap the power board if a FET dies |

Net names are identical in both variants. Recommended KiCad structure: hierarchical sheets `power.kicad_sch`, `logic.kicad_sch`, `interface.kicad_sch`, shared by two projects (A and B). In A, the interface sheet only passes nets through; in B it contains the four headers.

---

## 1. Electrical specification

| Parameter | Target |
|---|---|
| Input voltage | 3S–6S LiPo (9.6–25.2 V). **4S–6S recommended**: at 3S the 7812 drops out and the 12 V rail sags to ~10 V, close to the IR2110 VCC UVLO |
| Absolute max input | 28 V (TVS standoff 28.2 V; FETs 60 V) |
| Continuous current | 30 A with aluminium plate; ~15–20 A without plate (validate in sim + bench) |
| Burst current | 40 A for 5 s |
| PWM | 16–24 kHz, complementary with hardware dead time. Start dead time at ~1 µs, tune down on a scope |
| Commutation | Sensorless back-EMF (ADC sampling or comparator; firmware choice) |
| Direction | Bidirectional (required for thrusters) |
| Control input | RC PWM 1000–2000 µs (1500 µs = stop in bidirectional mode), DShot300/600 |
| Telemetry | Optional UART TX pad |
| MCU | dsPIC33EP64MC202-E/SP, 3.3 V, internal FRC + PLL, 70 MIPS |
| Gate drive | 3 × IR2110, VCC = +12 V (L7812), VDD (logic) = +3V3, bootstrap high side |
| Sensing | DC bus current (1 mΩ low-side shunt + on-chip op-amp), 3 phase voltages (back-EMF dividers). Battery voltage is read from the high-side phase divider during PWM on-time; the neutral is computed in firmware (v0.2). **No temperature sensor** |
| Firmware protections | Overcurrent, undervoltage (measured while a phase is driven high), stall, signal loss → stop. No over-temperature sensing in v0.2: use a conservative current-over-time limit |
| Signal input level | 3.3 V or 5 V logic (input must go to a 5 V-tolerant, non-analog pin) |

---

## 2. Net names

| Net | Description |
|---|---|
| `VBAT` | Battery +, high-side drains (FET tabs) |
| `PGND` | Low-side sources, bulk cap −, shunt top. **Power return** |
| `GND` | Battery −, shunt bottom, all logic ground |
| `PHASE_A/B/C` | Phase nodes: high-side source, low-side drain/tab, motor pad, driver VS |
| `HO_A/B/C`, `LO_A/B/C` | Gate driver outputs (before gate resistor) |
| `G_AH G_AL G_BH G_BL G_CH G_CL` | FET gates (after gate resistor) |
| `VB_A/B/C` | Bootstrap supply nodes |
| `AH_IN AL_IN BH_IN BL_IN CH_IN CL_IN` | PWM signals, MCU → driver |
| `DRV_SD` | Driver shutdown, shared by all three drivers (high = outputs off) |
| `BEMF_A/B/C` | Divided phase voltages |
| `ISENSE_P` | Kelvin tap, PGND side of shunt |
| `ISENSE_N` | Kelvin tap, GND side of shunt |
| `ISNS_F` | Filtered current sense, into op-amp |
| `+12V`, `+3V3` | Regulated rails |
| `SIG_IN` / `SIG_MCU` | Control input at pad / at MCU pin |
| `TLM` | Telemetry UART TX |
| `MCLR`, `PGED`, `PGEC` | Programming / reset |

**Ground rule:** `PGND` and `GND` are joined only through RS101. Kelvin lines leave the shunt pads through net ties: **NT101** (`PGND`–`ISENSE_P`) and **NT102** (`GND`–`ISENSE_N`).

---

## 3. Power section (100-series)

### 3.1 FETs — IRFB3206PBF
Footprint: `TO-220-3_Horizontal_TabDown`, tab bolted flat to the PCB with M3.
TO-220 pinout: 1 = Gate, 2 = Drain (tab), 3 = Source.

| Ref | Role | G | D / tab | S |
|---|---|---|---|---|
| Q101 | Phase A high | G_AH | VBAT | PHASE_A |
| Q102 | Phase A low | G_AL | PHASE_A | PGND |
| Q103 | Phase B high | G_BH | VBAT | PHASE_B |
| Q104 | Phase B low | G_BL | PHASE_B | PGND |
| Q105 | Phase C high | G_CH | VBAT | PHASE_C |
| Q106 | Phase C low | G_CL | PHASE_C | PGND |

### 3.2 Gate network (each within 5 mm of its gate pin)

| Ref | Value | Connection |
|---|---|---|
| R101 | 10 Ω | HO_A – G_AH |
| R102 | 10 Ω | LO_A – G_AL |
| R103 | 10 Ω | HO_B – G_BH |
| R104 | 10 Ω | LO_B – G_BL |
| R105 | 10 Ω | HO_C – G_CH |
| R106 | 10 Ω | LO_C – G_CL |
| D101–D106 | UF4007 | Across R101–R106 respectively. **Anode at the gate side, cathode at the driver side** (fast turn-off) |
| R107 | 10 kΩ | G_AH – **PHASE_A** (high-side pulldown goes gate→source, not to ground) |
| R108 | 10 kΩ | G_AL – PGND |
| R109 | 10 kΩ | G_BH – PHASE_B |
| R110 | 10 kΩ | G_BL – PGND |
| R111 | 10 kΩ | G_CH – PHASE_C |
| R112 | 10 kΩ | G_CL – PGND |

The pulldowns live on the power board so the FETs stay off when the logic board is unplugged (stack build).

### 3.3 DC bus, shunt, protection

| Ref | Value | Connection | Notes |
|---|---|---|---|
| C101, C102 | 470 µF 50 V low-ESR (EKY) | + VBAT, − PGND | Laid flat, ≤ 10 mm tall. Place at the bus, between the phase columns and the battery pads |
| C103 | 10 µF 50 V ceramic | VBAT – PGND | At phase A column, bridging Q101 drain and Q102 source |
| C104 | 10 µF 50 V ceramic | VBAT – PGND | At phase B column |
| C105 | 10 µF 50 V ceramic | VBAT – PGND | At phase C column |
| RS101 | 1 mΩ 3 W shunt | PGND ↔ GND | Low-side bus shunt. Kelvin taps from the inner edges of the pads |
| NT101 | Net tie | PGND – ISENSE_P | At RS101 PGND pad |
| NT102 | Net tie | GND – ISENSE_N | At RS101 GND pad |
| D107 | P6KE33A | K → VBAT, A → GND | At the battery pads |

Bulk caps go to PGND (not GND) so the switching ripple circulates locally and does not pass through the shunt.

### 3.4 Back-EMF dividers

| Ref | Value | Connection |
|---|---|---|
| R113 | 10 kΩ | PHASE_A – BEMF_A |
| R114 | 1 kΩ | BEMF_A – GND |
| R115 | 10 kΩ | PHASE_B – BEMF_B |
| R116 | 1 kΩ | BEMF_B – GND |
| R117 | 10 kΩ | PHASE_C – BEMF_C |
| R118 | 1 kΩ | BEMF_C – GND |

Scale: 25.2 V → 2.29 V (ratio 1/11). Max measurable 36.3 V.

v0.2: the R119–R121 neutral star is removed. Firmware computes the neutral from the three phase samples (needs simultaneous sampling: 10-bit mode, four sample-and-holds). Battery voltage is sampled from the divider of whichever phase is driven high during the PWM on-time (phase = VBAT less the FET drop); it cannot be read with the drivers off or at very low duty (hold the last value).

### 3.5 Temperature
Removed in v0.2 (RT101 and R211 deleted; no spare analog pin). Use a current-over-time limit. The MCU's on-chip temperature measurement is only a weak proxy for FET temperature.

### 3.6 Pads and holes

| Ref | Net | Spec |
|---|---|---|
| P101 | VBAT (BAT+) | PTH, 2.2 mm drill, 4.5 mm pad, for 14 AWG. Large "+" silkscreen |
| P102 | GND (BAT−) | Same |
| P103 | PHASE_A (MOT A) | Same |
| P104 | PHASE_B (MOT B) | Same |
| P105 | PHASE_C (MOT C) | Same |
| H101–H106 | FET tab bolts | 3.2 mm PTH inside each tab pad (connected to that tab's net) |
| H107–H110 | Mounting | 3.2 mm NPTH, 3.5 mm from edges, 6 mm copper keep-out |
| — | Strain relief | 1.5 × 3 mm zip-tie slots behind each wire pad pair |

### 3.7 Stack-build interface — power side
J101, J102: 1×12 straight male 2.54 mm headers on the power half, top side (pinout in §5). Not fitted in the card build.

---

## 4. Logic section (200-series)

### 4.1 MCU — U201 dsPIC33EP64MC202-E/SP (SPDIP-28)

All pin numbers were checked against the datasheet pin diagram (`docs/DATASHEET_VERIFICATION.md`). The final assignment, including the former *assign* rows, is in the table below and in `docs/PIN_ASSIGNMENT.md`.

| Pin | Function | Net |
|---|---|---|
| 1 | MCLR | MCLR |
| 8, 19 | VSS | GND |
| 13 | VDD | +3V3 |
| 20 | VCAP | VCAP (C216) |
| 27 | AVSS | GND |
| 28 | AVDD | +3V3 |
| 25 / 26 | PWM1H / PWM1L | AH_IN / AL_IN |
| 23 / 24 | PWM2H / PWM2L | BH_IN / BL_IN |
| 21 / 22 | PWM3H / PWM3L | CH_IN / CL_IN |
| 5 / 6 / 7 | AN3 / AN4 / AN5 | BEMF_A / BEMF_B / BEMF_C |
| 3 | OA2IN+ (C2IN1+, AN1) | ISNS_F |
| 4 | OA2IN− (C2IN1−, AN2) | OA_FB (R204/R205 node) |
| 2 | OA2OUT (AN0, also routed to ADC internally) | OA_OUT |
| 11 | RP36 / RB4, **5 V tolerant, non-analog** (input capture via PPS) | SIG_MCU |
| 12 | RP20 / RA4 (UART TX via PPS) | TLM |
| 9 | RA2 (GPIO) | DRV_SD |
| 10 | RA3 (GPIO) | LED_DRV |
| 14 / 15 | PGED2 / PGEC2 (digital pair, not shared with analog inputs) | PGED / PGEC |

All six analog pins (AN0–AN5) are used. Pins 16–18 are free (digital only).

Unused OSC1/OSC2: no crystal; available as GPIO.

### 4.2 Gate drivers — U202 (phase A), U203 (B), U204 (C): IR2110PBF (PDIP-14)

Pinout (verify against datasheet): 1 LO, 2 COM, 3 VCC, 4 NC, 5 VS, 6 VB, 7 HO, 8 NC, 9 VDD, 10 HIN, 11 SD, 12 LIN, 13 VSS, 14 NC.

| Pin | U202 (A) | U203 (B) | U204 (C) |
|---|---|---|---|
| 1 LO | LO_A | LO_B | LO_C |
| 2 COM | GND | GND | GND |
| 3 VCC | +12V | +12V | +12V |
| 5 VS | PHASE_A | PHASE_B | PHASE_C |
| 6 VB | VB_A | VB_B | VB_C |
| 7 HO | HO_A | HO_B | HO_C |
| 9 VDD | +3V3 | +3V3 | +3V3 |
| 10 HIN | AH_IN | BH_IN | CH_IN |
| 11 SD | DRV_SD | DRV_SD | DRV_SD |
| 12 LIN | AL_IN | BL_IN | CL_IN |
| 13 VSS | GND | GND | GND |

### 4.3 Driver support

| Ref | Value | Connection | Placement |
|---|---|---|---|
| D201 / D202 / D203 | UF4007 | A → +12V, K → VB_A / VB_B / VB_C | ≤ 10 mm from VB pin |
| C201 / C202 / C203 | 10 µF 50 V ceramic | VB_x – PHASE_x (bootstrap) | ≤ 5 mm from VB/VS pins |
| C204 / C205 / C206 | 10 µF 50 V ceramic | +12V – GND | At VCC/COM pins of U202/U203/U204 |
| C207 / C208 / C209 | 100 nF | +12V – GND | Directly at VCC/COM pins |
| C210 / C211 / C212 | 100 nF | +3V3 – GND | Directly at VDD/VSS pins |
| R202 | 10 kΩ | DRV_SD – +3V3 | Drivers **disabled by default** until the MCU pulls SD low |

### 4.4 Supplies

| Ref | Part | Pins → nets | Notes |
|---|---|---|---|
| U205 | L7812CV (TO-220, horizontal tab-down) | 1 IN → VBAT, 2 GND → GND, 3 OUT → +12V | Tab = GND. Bolt/solder to GND pour. ~1 W at 6S |
| U206 | LD1117V33 (TO-220, horizontal tab-down) | 1 GND → GND, 2 OUT → +3V3, 3 IN → +12V | **Different pinout from 7812.** Tab = OUT (+3V3), use a +3V3 copper island, NOT GND |
| C213 | 10 µF 50 V | VBAT – GND | At U205 input |
| C214 | 10 µF 50 V | +12V – GND | At U205 output / U206 input |
| C215 | 10 µF 50 V | +3V3 – GND | At U206 output. Verify LD1117 stability with ceramic; add electrolytic if it oscillates |
| C216 | 10 µF 50 V ceramic | VCAP – GND | ≤ 5 mm from pin 20. Must be ceramic |
| C217 | 100 nF | +3V3 – GND | At VDD pin 13 |
| C218 | 100 nF | +3V3 – GND | At AVDD pin 28 |

### 4.5 Sensing and I/O

| Ref | Value | Connection | Notes |
|---|---|---|---|
| R203 | 1 kΩ | ISENSE_P – ISNS_F | RC filter, fc ≈ 1.6 kHz (lower C for faster cycle-by-cycle limiting) |
| C219 | 100 nF | ISNS_F – ISENSE_N | Filter cap referenced to the Kelvin return |
| R204 | 10 kΩ | OA_OUT – OA_FB | Op-amp feedback |
| R205 | 1 kΩ | OA_FB – ISENSE_N | Gain = 11 → 30 A × 1 mΩ = 30 mV → 330 mV |
| R208 | 1 kΩ | SIG_IN – SIG_MCU | Input series resistor |
| R209 | 10 kΩ | SIG_MCU – GND | Pulldown: no signal = stop |
| R210 | 1 kΩ | LED_DRV – LED201 anode | |
| LED201 | 3 mm red | Cathode → GND | Status |
| R201 | 10 kΩ | MCLR – +3V3 | |

### 4.6 Pads

| Ref | Pins | Notes |
|---|---|---|
| P201 | SIG_IN | Signal pad |
| P202 | GND | Signal ground pad (next to P201) |
| P203 | TLM | Optional telemetry |
| J203 | ICSP, 6 pads at 2.54 mm: 1 MCLR, 2 +3V3, 3 GND, 4 PGED, 5 PGEC, 6 NC | Pads only (PICkit/Snap pinout). Keep reachable on the assembled ESC |
| H201–H204 | Mounting | 3.2 mm NPTH; **same positions as H107–H110** on the power half (needed for the stack build) |

### 4.7 Stack-build interface — logic side
J201, J202: 1×12 female 2.54 mm DuPont headers, mounted on the **bottom** of the logic half (soldered from the top). Not fitted in the card build.

---

## 5. Interface pinout (stack-build headers, and the nets that cross the snap line)

Mated pairs: **J101 ↔ J201** (gate), **J102 ↔ J202** (sense/power). Each header pad connects only to the nets of its own half. Put the two rows on opposite edges of the 60 × 60 mm board for mechanical alignment, and place each header at the same board coordinates as its mate on the other half. Mark pin 1 on both halves and add an asymmetric feature (e.g., a silkscreen arrow + offset mounting hole) so the stack can't be mated rotated 180°.

The same nets also cross the snap line as tracks (card build). A net that is listed twice below (VBAT, GND) can cross on one track each; use several tracks for GND.

### J101 / J201 — Gate (place along the edge nearest the FET gates)

| Pin | Net | Pin | Net |
|---|---|---|---|
| 1 | GND | 7 | PHASE_B (VS_B) |
| 2 | LO_A | 8 | HO_B |
| 3 | PHASE_A (VS_A) | 9 | GND |
| 4 | HO_A | 10 | LO_C |
| 5 | GND | 11 | PHASE_C (VS_C) |
| 6 | LO_B | 12 | HO_C |

Pattern per phase: GND, LO, VS, HO — each gate signal sits next to its own return.
On the power board, route each `PHASE_x` header pin from the **high-side source pin** of its FET (Kelvin), not from the motor pad.

### J102 / J202 — Sense and power

| Pin | Net | Pin | Net |
|---|---|---|---|
| 1 | VBAT | 7 | BEMF_C |
| 2 | VBAT | 8 | reserved (NC) |
| 3 | GND | 9 | GND |
| 4 | GND | 10 | ISENSE_P |
| 5 | BEMF_A | 11 | ISENSE_N |
| 6 | BEMF_B | 12 | reserved (NC) |

Logic board draws < 100 mA from VBAT; two pins are plenty. **No high current crosses the headers.**

### Card build
Do not fit J101/J102/J201/J202. The nets in the tables above cross the snap line as tracks. Keep the logic half on the side of the gate-network edge so HO/LO/VS traces stay short (< 25 mm). The panel must be laid out so the logic half sits next to the power half's gate-network edge.

---

## 6. PCB specification

### 6.1 Fabrication
- 4 layers, 1.6 mm, FR-4 (Tg ≥ 130 °C), standard fab stackup.
- Copper: typical default is 1 oz outer / 0.5 oz inner. Use 2 oz outer if the fab offers it cheaply (helps current and heat spreading). Confirm with your fab.
- Finish: HASL lead-free or ENIG. Solder mask both sides; mask **opened** on top under FET and regulator tabs.
- Design rules: track/space 0.2/0.2 mm general; **≥ 0.5 mm clearance** between VBAT, PHASE_x, PGND, GND islands on outer layers (≥ 0.3 mm inner). Vias 0.3 mm drill / 0.6 mm pad.

### 6.2 Layer assignment

| Layer | Power section | Logic section |
|---|---|---|
| L1 (top) | Component side. VBAT island (3 high-side tabs), PHASE_A/B/C islands (low-side tabs + motor pads), PGND strip, GND battery-pad area | Components, signals |
| L2 | **PGND plane** (continuous under the bridge) | **Solid GND plane**, unbroken |
| L3 | **VBAT plane** | +12V and +3V3 pours, VBAT feed to U205 |
| L4 (bottom) | Mirror of L1 islands (current + heat spreading to plate). Mask ON (insulation under thermal pad) | Signals (minimal); GND fill |

In a typical 4-layer stackup, L1–L2 and L3–L4 are tightly coupled (thin prepreg) and L2–L3 is the thick core. The commutation loop closes vertically: C103–C105 sit across the VBAT island (L1) and PGND, with vias straight down into L2/L3.

**Ground across the snap line:** the PGND plane must not extend into the logic section. The logic GND plane (L2) connects to the power section **only** at RS101's GND pad (via GND pour to the battery pad). Leave a ≥ 1 mm moat on L2/L3 between sections (this is also the snap line, so the planes are already pulled back from the break); only Kelvin, gate and BEMF traces and the logic GND/VBAT feed cross it.

### 6.3 Board layout

**Power half (60 × 60 mm).** Three phase columns of ~20 mm, top to bottom:

```
┌─────────────────────── 60 mm ───────────────────────┐
│ ████ VBAT island — Q101 / Q103 / Q105 tabs ████      │ ~16 mm
│  G D S       G D S       G D S   (hi leads)         │ ~5 mm  ← gate network here
│ [PHASE_A: Q102 tab][PHASE_B: Q104][PHASE_C: Q106]   │ ~18 mm ← motor pads P103–P105
│  G D S       G D S       G D S   (lo leads)         │ ~5 mm  ← gate network here
│ ══ PGND strip ══ RS101 ══ GND │ P101 BAT+  P102 BAT− │ ~8 mm
│ (C101)(C102) laid flat, D107 at battery pads        │ ~10 mm
└─────────────────────────────────────────────────────┘
```

- C103/C104/C105: one per column, placed to bridge that column's VBAT tab area and its low-side source/PGND with the shortest possible loop.
- BEMF dividers R113–R118: at the column edges nearest the logic half. Top resistor near the phase island, divided node toward the logic side.
- RS101 between the PGND strip and the battery-negative pad; Kelvin traces from its inner pad edges, routed as a tight pair.

**Logic half (60 × 60 mm):**
- U202–U204 in a row along the snap-line edge, next to the gate-header row, each aligned with its phase column.
- U201 behind the drivers; PWM pins 21–26 face the drivers.
- U205/U206 at the corner furthest from U201's analog pins.
- J203 ICSP at an outer edge.

### 6.4 Routing rules
1. **Commutation loop first.** VBAT → high FET → PHASE → low FET → PGND → C10x → VBAT: smallest possible area per column. Route and verify this before anything else.
2. **High-current islands are pours, not traces.** VBAT, PHASE_x, PGND, battery GND: poured on L1 and L4 (plus L2/L3 planes in the power section), stitched with via arrays. Rule of thumb: ≥ 1 via (0.3 mm) per amp at every layer transition → **≥ 30–40 vias** where full current changes layer. Effective width ≥ 12–15 mm on the main bus path.
3. **Gate loops.** Route HO_x paired with PHASE_x (its return), and LO_x paired with GND/PGND. Trace width 0.5 mm. Keep gate resistor, turn-off diode and pulldown within 5 mm of the FET gate pin.
4. **Bootstrap.** C20x within 5 mm of the VB/VS pins; D20x close.
5. **Kelvin sense.** ISENSE_P/ISENSE_N as a parallel pair from the shunt pads to R203/R205 and the header; never share copper with the power path; keep away from PHASE islands.
6. **BEMF signals.** Divided nodes routed away from PHASE pours, over the GND plane, ≤ 0.25 mm traces.
7. **Phase nodes** never pass under the MCU or analog traces.
8. **Snap line.** Inner planes pulled back 1 mm from the break; no copper pours within 1 mm. Only the crossing signal tracks of §5 pass the line, at right angles, on L1/L4 or the inner signal layers, grouped so the cut is clean. 3 mouse-bite tabs, each 5 mm wide, 5 × 0.5 mm NPTH holes at 0.8 mm pitch, inset into the board edge, placed between the track groups. After snapping in the stack build, file the edge and coat it (exposed track ends). Decide mouse-bites vs V-score with the fab before placement.

### 6.5 Test points (THT loop or 1 mm pads)
TP1 +12V, TP2 +3V3, TP3 GND (hook), TP4–TP6 PHASE_A/B/C (power section, on L1 near motor pads), TP7 ISNS_F, TP9 DRV_SD (TP8 BEMF_N removed in v0.2; number not reused).

### 6.6 Silkscreen
Project name + version + version, "3S–6S / 30 A", large BAT+ / BAT− / A / B / C, pin-1 marks on all headers, ICSP pin 1, mating orientation arrow, "DO NOT power without logic board" warning near the snap line (stack build), designators on all parts.

---

## 7. Thermal design and simulation inputs

### 7.1 Loss budget (6S, 30 A continuous, 24 kHz, worst case)

| Source | Estimate | Basis |
|---|---|---|
| Each FET, conduction | ~1.5 W average | I²·R with Rds(on) ≈ 5 mΩ hot, conducting 1/3 of the electrical cycle |
| Each FET, switching | ~0.6 W average | ≈ ½·V·I·(tr+tf)·f ≈ 1.8 W while that FET is the PWM'd one, 1/3 of the time |
| **Each FET total** | **~2.1 W avg** (peak ~6 W while conducting + switching) | |
| **All six FETs** | **~12.6 W** | |
| RS101 | 0.9 W | 30² × 1 mΩ |
| U205 (7812) | ~1.0 W | (25.2 − 12) V × ~80 mA |
| U206 (LD1117) | ~0.6 W | (12 − 3.3) V × ~65 mA |
| C101/C102 ripple | < 0.2 W | Negligible |

Treat these as estimates; replace with measured values after bring-up.

### 7.2 Thermal path (each FET)
Tab → thermal paste → exposed copper island (L1) → via array → L2/L3/L4 copper → solder mask → silicone thermal pad → aluminium plate → robot frame / endcap / water.

- Tab pad: mask-free copper ≥ 11 × 14 mm, plus the surrounding island.
- **Via array under each tab: ≥ 40 vias, 0.3–0.4 mm drill, 1.0–1.2 mm pitch**, avoiding the bolt hole; tented on L4.
- Thermal pad: one sheet over the whole underside of the power section, ≥ 1.5 W/m·K (3 W/m·K preferred), 0.5–1.0 mm.
- Plate: aluminium ≥ 3 mm, bolted through H101–H110.
- Fasteners: tab bolts and mounting holes pass through live copper → **nylon M3 screws, or metal M3 with insulating shoulder washers at the plate.** Otherwise the plate shorts VBAT and the phases together.

Hand-calc sanity check per FET (use to judge the simulation):
θjc ≈ 0.5 K/W · tab-to-copper (paste) ≈ 0.5 K/W · 40-via array ≈ 4–5 K/W · thermal pad ≈ 1 K/W
→ **≈ 6–7 K/W junction-to-plate** → ~15 °C rise at 2.1 W average, ~40 °C at the 6 W peak.

### 7.3 Simulation cases (KiCad thermal tool)

| Case | Conditions | Pass criteria |
|---|---|---|
| T1 | 30 A continuous, 6S, plate held at 40 °C | FET tab ≤ 100 °C, PCB ≤ 105 °C, C101/C102 ≤ 85 °C |
| T2 | No plate, still air 40 °C | Find max continuous current where FET tab ≤ 100 °C → sets the "no heatsink" rating |
| T3 | Underwater tube: plate = endcap at 32 °C water, internal air 50 °C | Same as T1 |
| T4 (B only) | Logic board 11 mm above the power board, still air | Logic board ≤ 85 °C; check that U205 is not heated by the FET zone |

Inputs: power per FET from §7.1, copper weights per your stackup, via count/size from layout, pad conductivity from the pad datasheet.
**Cross-check:** the tool is new and unvalidated, so compare its results with the hand calc in §7.2 and with a thermocouple on a FET tab during bench tests (§9). Trust the measurement over either.

### 7.4 Placement for heat
- Keep U201 and C101/C102 ≥ 10 mm from the nearest FET tab.
- Spread the three phase columns evenly; don't cluster.
- U205 tab on a GND pour with a via array (~10 vias); U206 tab on its own +3V3 island.
- Stack build: keep the logic board's tallest/most heat-sensitive parts off the area directly above the low-side FETs if possible.

---

## 8. Mechanical and robustness

- FETs bolted flat (tab-down) — leads carry no mechanical load.
- Wire pads: 2.2 mm PTH for 14 AWG, zip-tie strain-relief slots behind every power and motor pad.
- Mounting: 4 × M3 at matching positions on both halves (needed for the stack build). Stack spacers: **11 mm nylon M3 standoffs** (matches typical male + female DuPont mated height; measure your actual headers).
- Max component height under the logic board (stack build): 10 mm (C101/C102 laid flat are the limit).
- Trim all THT leads flush on the logic board underside (stack build) and add Kapton over the power board's top-side leads under the stack.
- Conformal coat after test; mask J101/J102/J201/J202 contacts, J203 ICSP pads and wire pads.
- Underwater: the ESC lives in a dry enclosure; the plate couples to the endcap/water.

Estimated assembled size:
- Card build: ~60 × 125 × 14 mm (+ pad + plate).
- Stack build: ~60 × 60 × 28 mm (+ pad + plate).

---

## 9. Bring-up and test

1. **Logic half alone (stack build: snapped logic board; card build: power half unpopulated or FETs not fitted).** Bench supply 16 V, 100 mA limit into VBAT. Check +12V, +3V3. Program U201 via J203. With DRV_SD high, verify HO/LO outputs stay low. Drive test PWM; scope HIN/LIN and HO/LO (HO referenced to VS).
2. **Power board, unpowered.** Check no short VBAT–PGND, VBAT–PHASE_x, PHASE_x–PGND (expect body-diode readings one way). Check RS101 continuity.
3. **Mated (stack) or whole (card), no motor.** 12–16 V, 0.5 A limit. Scope gate-source on Q101 and Q102 together: confirm dead time, no overlap, supply current stays at idle (no shoot-through).
4. **Motor, low power.** 2 A limit, low throttle, both directions. Confirm BEMF waveforms and commutation.
5. **Current calibration.** Known load; compare OA_OUT reading to a clamp meter.
6. **Thermal soak.** 10 / 20 / 30 A steps for 5 min each on the plate; thermocouple on Q102 tab and RS101. Compare against T1.
7. **Protection tests.** Signal unplug → stop; undervoltage cutoff; locked-rotor → overcurrent trip.

---

## 10. BOM changes from the current CSV

Per ESC:

| Item | Current CSV | This spec | Change |
|---|---|---|---|
| 100 nF | 8 | 9 (C207–C212, C217–C219) | +1 |
| 10 kΩ | 15 | 13 (R107–R113, R115, R117, R201, R202, R204, R209) | −2 |
| 1 kΩ | 7 | 7 (R114, R116, R118, R203, R205, R208, R210) | — |
| 10 µF | 13 | 13 (C103–C105, C201–C206, C213–C216) | — |
| UF4007 | 9 | 9 (D101–D106, D201–D203) | — |
| 1×12 male 2.54 header | — | 2 (stack build only) | new |
| 1×12 female 2.54 header | — | 2 (stack build only) | new |
| Nylon M3 screws/nuts, 11 mm standoffs, thermal pad sheet, Al plate | — | per build | non-LCSC |

---

## 11. Verify before capture/fab

- [ ] dsPIC33EP64MC202 SPDIP-28 pin diagram: all pin numbers in §4.1, which pins are ANx / OAx / RPx / 5 V tolerant, number of op-amps/comparators on the 28-pin part.
- [ ] IR2110 pinout; input VIH at VDD = 3.3 V; VCC UVLO vs. 3S operation.
- [ ] TO-220 pinouts: IRFB3206 (G-D-S), L7812CV (IN-GND-OUT), LD1117V33 (GND-OUT-IN).
- [ ] LD1117V33 output stability with a 10 µF ceramic.
- [ ] RS101 (C695946) lead spacing and footprint.
- [ ] Fab stackup: prepreg/core thicknesses, copper weights, cost of 2 oz outer.
- [ ] Actual mated height of the DuPont headers you buy → standoff length.
- [ ] Thermal tool results vs. hand calc and thermocouple.
- [ ] (v0.2) VBAT-from-phase sampling: settling time after the switching edge, minimum duty at which it is valid, accuracy vs a meter.
- [ ] (v0.2) Op-amp zero-current offset calibration (datasheet offset ±30 mV max vs 30 mV full scale) and negative-offset clipping at the op-amp output.
- [ ] (v0.2) Computed neutral: accuracy with 1 % dividers, simultaneous sampling in 10-bit mode.
- [ ] (v0.2) No hardware overcurrent trip: confirm firmware latency and FET survival in a locked-rotor test with a current-limited supply.
- [ ] C101/C102 lying-flat height vs. stack gap (stack build).

---

## 12. Revision log

| Version | Date | Notes |
|---|---|---|
| 0.1 | 2026-12-14 | First draft: two variants (Card / Stack), full netlist, layout and thermal guidance |
| 0.2 | 2026-12-14 | Minimum-parts sensing (option A). Removed R119–R121 (neutral star), R206/R207 (battery divider), R211 and RT101 (NTC), TP8. Removed nets BEMF_N, VBAT_SNS, TEMP. J102/J202 pins 8 and 12 reserved (NC). Pin assignment finalised. Reason: the 28-pin dsPIC has six analog pins, three taken by the op-amp |
| 0.3 | 2026-12-17 | One design, two builds. Card and Stack variants merged into one PCB panel and one KiCad project (`hardware/openesc/`). Card = panel left whole (tracks cross the snap line); Stack = panel snapped, headers J101/J102/J201/J202 fitted. Headers wired to their own half only, so no mirrored placement is needed. Panel ~60 × 125 mm; card build is ~15 mm longer than the old 60 × 110 mm card |
