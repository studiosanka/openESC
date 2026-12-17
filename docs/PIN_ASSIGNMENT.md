# MCU pin assignment: dsPIC33EP64MC202-E/SP (SPDIP-28)

Pin functions are from the Microchip datasheet pin diagram (DS70000657J, p5). Used by `tools/gen_schematic.py` (`MCU_NETS`). Decision for spec v0.2: **"option A", minimum parts** (below).

| Pin | Datasheet function | Net | 5 V tol. | Note |
|---|---|---|---|---|
| 1 | MCLR | `MCLR` | yes | 10 k pull-up R201, ICSP |
| 2 | AN0 / OA2OUT / RA0 | `OA_OUT` | no | Op-amp 2 output (the ADC reads it internally) |
| 3 | AN1 / C2IN1+ / RA1 | `ISNS_F` | no | Op-amp 2 non-inverting input |
| 4 | AN2 / C2IN1- / RB0 | `OA_FB` | no | Op-amp 2 inverting input (R204/R205 node) |
| 5 | AN3 / OA1OUT / RB1 | `BEMF_A` | no | ADC |
| 6 | AN4 / C1IN1+ / RB2 | `BEMF_B` | no | ADC |
| 7 | AN5 / C1IN1- / RB3 | `BEMF_C` | no | ADC |
| 8, 19, 27 | VSS, VSS, AVSS | `GND` | | |
| 9 | OSC1 / RA2 | `DRV_SD` | no | GPIO, high = drivers off (R202 pull-up) |
| 10 | OSC2 / RA3 | unused (no-connect) | no | GPIO |
| 11 | FLT32 / RP36 / RB4 | `SIG_MCU` | **yes** | Input capture via PPS (RC PWM / DShot) |
| 12 | RP20 / RA4 | `TLM` | no | UART TX via PPS |
| 13, 28 | VDD, AVDD | `+3V3` | | |
| 14 | PGED2 / RB5 | `PGED` | yes | ICSP data (config bit `ICS = PGD2`) |
| 15 | PGEC2 / RB6 | `PGEC` | yes | ICSP clock |
| 16, 17, 18 | RB7, RB8, RB9 | no-connect | | Free (digital only) |
| 20 | VCAP | `VCAP` | | 10 µF ceramic C216 |
| 21 / 22 | PWM3H / PWM3L (RB10/RB11) | `CH_IN` / `CL_IN` | yes | |
| 23 / 24 | PWM2H / PWM2L (RB12/RB13) | `BH_IN` / `BL_IN` | yes | |
| 25 / 26 | PWM1H / PWM1L (RB14/RB15) | `AH_IN` / `AL_IN` | yes | |

## Analog budget (why option A)

The 28-pin part has **six analog inputs (AN0-AN5, pins 2-7)**. The on-chip op-amp takes three of them (2, 3, 4); the three back-EMF inputs take the rest (5, 6, 7). The original spec also wanted battery voltage, a virtual neutral and a temperature input, which cannot fit.

**Option A (chosen, minimum parts):** keep the MCU and the on-chip op-amp, and derive the extras instead of adding parts.

| Signal | How it is obtained | Removed parts |
|---|---|---|
| Battery voltage | Sampled from the divider of the phase driven **high**, during the PWM on-time (phase = VBAT less the FET drop). Not readable with the drivers off or at very low duty: hold the last value | R206, R207 |
| Virtual neutral | Computed in firmware from the three phase samples (needs simultaneous sampling: 10-bit mode, four S&H) | R119, R120, R121 |
| FET temperature | Not measured. Use a conservative current-over-time limit | RT101, R211 |

Also removed: test point TP8. J102/J202 pins 8 and 12 (formerly BEMF_N and TEMP) are reserved no-connects so the header pinout does not change. Net: **8 parts fewer, none added**.

Options considered and not chosen: an external op-amp (its output still needs an ADC pin, so it fits with zero spare and no BEMF_N), an analog mux, a 44-pin dsPIC (not through-hole), and a different MCU in DIP (e.g. dsPIC30F4011, 9 analog inputs). Any of these can be revisited without changing the power stage; in the stack build only the logic board changes.

## Consequences to design for

1. **Sampling is PWM-synchronous.** Trigger the ADC from the PWM so the high phase is sampled in its on-window. Settling after the switching edge is estimated at 1-2 µs (not measured), which implies a minimum duty of roughly 8% at 20 kHz.
2. **Undervoltage cutoff works only while driving.** Consider a short test pulse before start, or accept that the start-up check is missing.
3. **Computed neutral accuracy** depends on divider matching (1% parts: estimated up to a few degrees of commutation timing).
4. **No over-temperature protection.** Derate the continuous current. The MCU's on-chip temperature measurement (CTMU) is only a weak proxy.
5. **Op-amp offset (CM42): ±30 mV max, ±5 mV typ**, against a 30 mV full-scale signal (30 A x 1 mΩ). With gain 11 the uncalibrated worst case is ±30 A. Measure the zero-current offset at start-up with the drivers off and subtract it. Check that a negative offset does not clip at the op-amp output; consider a higher gain or a 2 mΩ shunt.
6. **Overcurrent protection is firmware-only.** Pin 11 (FLT32, the PWM fault input) carries the signal input, and no comparator is free, so there is no hardware trip. Verify firmware latency and FET survival in a locked-rotor test on a current-limited supply.
