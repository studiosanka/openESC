# MCU pin assignment: dsPIC33EP64MC202-E/SP (SPDIP-28)

Pin functions are from the Microchip datasheet pin diagram (DS70000657J, p5). Used by `tools/gen_schematic.py` (`MCU_NETS`).

| Pin | Datasheet function | Net | 5 V tol. | Note |
|---|---|---|---|---|
| 1 | MCLR | `MCLR` | yes | 10 k pull-up R201, ICSP |
| 2 | AN0 / OA2OUT / RA0 | `OA_OUT` | no | Op-amp 2 output (ADC reads it internally) |
| 3 | AN1 / C2IN1+ / RA1 | `ISNS_F` | no | Op-amp 2 non-inverting input |
| 4 | AN2 / C2IN1- / RB0 | `OA_FB` | no | Op-amp 2 inverting input (R204/R205 node) |
| 5 | AN3 / OA1OUT / RB1 | `BEMF_A` | no | ADC |
| 6 | AN4 / C1IN1+ / RB2 | `BEMF_B` | no | ADC |
| 7 | AN5 / C1IN1- / RB3 | `BEMF_C` | no | ADC |
| 8, 19, 27 | VSS, VSS, AVSS | `GND` | | |
| 9 | OSC1 / RA2 | `DRV_SD` | no | GPIO, high = drivers off (R202 pull-up) |
| 10 | OSC2 / RA3 | `LED_DRV` | no | GPIO |
| 11 | FLT32 / RP36 / RB4 | `SIG_MCU` | **yes** | Input capture via PPS (RC PWM / DShot) |
| 12 | RP20 / RA4 | `TLM` | no | UART TX via PPS |
| 13, 28 | VDD, AVDD | `+3V3` | | |
| 14 | PGED2 / RB5 | `PGED` | yes | ICSP data (ICS = PGD2 in config bits) |
| 15 | PGEC2 / RB6 | `PGEC` | yes | ICSP clock |
| 16, 17, 18 | RB7, RB8, RB9 | no-connect | | Free |
| 20 | VCAP | `VCAP` | | 10 µF ceramic C216 |
| 21 / 22 | PWM3H / PWM3L (RB10/RB11) | `CH_IN` / `CL_IN` | yes | |
| 23 / 24 | PWM2H / PWM2L (RB12/RB13) | `BH_IN` / `BL_IN` | yes | |
| 25 / 26 | PWM1H / PWM1L (RB14/RB15) | `AH_IN` / `AL_IN` | yes | |

## OPEN ISSUE: not enough analog pins

The 28-pin part has **six analog inputs (AN0-AN5, pins 2-7)**. The op-amp needs three of them (2, 3, 4). The spec asks for six more analog signals; only three fit:

| Signal | Status |
|---|---|
| `BEMF_A`, `BEMF_B`, `BEMF_C` | Assigned (pins 5, 6, 7) |
| `BEMF_N` virtual neutral | **No pin.** Firmware can compute the neutral from the three phase samples (4 S&H, simultaneous sampling), so the star network is optional |
| `VBAT_SNS` | **No pin.** Undervoltage cutoff has no direct measurement |
| `TEMP` (NTC, optional) | **No pin.** Over-temperature protection unavailable |

The nets, dividers and header pins still exist in the schematic so the board does not change if one of the fixes below is chosen.

Options (needs a decision, not made here):

1. **dsPIC33EP64MC204** (44-pin): more analog pins, but TQFP/QFN, not through-hole. Breaks the DIY goal.
2. **External analog mux** (e.g. CD4051, DIP-16) on one AN pin for `VBAT_SNS`/`TEMP`/`BEMF_N`: slow signals only, one extra THT part.
3. **Drop the on-chip op-amp** for an external one (e.g. MCP6002 or LM358, DIP-8). Frees pins 2, 3, 4, **but the op-amp output still needs one ADC pin**. Net budget on the 6 analog pins: `OA_OUT`, `BEMF_A/B/C`, `VBAT_SNS`, `TEMP` = 6, so it fits with **zero spare** and `BEMF_N` still unassigned (compute the neutral in firmware). Also removes the ±30 mV on-chip op-amp offset, but see the single-supply caveat below.
4. **Different MCU in a DIP package with more analog pins**, e.g. dsPIC30F4011 (PDIP-40, 9 analog inputs, 6 PWM outputs with hardware dead time, no on-chip op-amp so it needs the external op-amp too). See the discussion in the project notes; not yet decided.

Correction (2026-12-14): an earlier version of this file said option 3 frees pins for all of `VBAT_SNS`, `TEMP` and `BEMF_N`. That was wrong: it forgot the op-amp output pin.

Current decision: **option 3 for now** (external op-amp), MCU choice still open.

## Current-sense risk: op-amp offset

CM42: op-amp offset ±30 mV max (±5 mV typ). Full scale is 30 mV (30 A x 1 mΩ). With gain 11 the worst-case offset error is ±30 A. Typical (±5 mV) is ±5 A. Firmware must measure the zero-current offset at start-up (drivers off) and subtract it; consider 2 mΩ or higher gain.

### Single-supply caveat for an external op-amp

A 3.3 V single-supply op-amp cannot output below its saturation voltage (a few mV for rail-to-rail types, ~20 mV for LM358). If its input offset is negative, the zero-current output clips at ~0 V and the firmware cannot measure the offset. Use a rail-to-rail input/output part with low offset, or add a small positive bias to the sense node. Choose and verify the part against its datasheet before capture.
