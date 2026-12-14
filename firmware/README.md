# OpenESC firmware

Firmware for the dsPIC33EP64MC202 on the OpenESC board. **Not started.** This folder holds the plan and the layout so the work has a home. Licence: Apache-2.0 (see the root `LICENSE`).

## Plan

| Item | Choice |
|---|---|
| Toolchain | MPLAB X IDE + XC16 compiler (free tier is enough for a first version). Project files go in `firmware/mplabx/` |
| Programmer | PICkit 4/5 or MPLAB Snap on the 6-pad **J203** (1 MCLR, 2 +3V3, 3 GND, 4 PGED, 5 PGEC). Config bits must select the **PGEC2/PGED2** pair: `#pragma config ICS = PGD2` |
| Clock | Internal FRC + PLL to 70 MIPS, no crystal (pins 9/10 are GPIO) |
| Motor control | Sensorless six-step (trapezoidal) first. Three complementary PWM pairs (PWM1/2/3), hardware dead time register, start at ~1 µs and tune on a scope |
| Back-EMF | ADC triggered from the PWM, `BEMF_A/B/C` on AN3/AN4/AN5, sampled simultaneously (10-bit mode, four S&H). Zero crossing against a neutral **computed in firmware** (no neutral resistor star) |
| Current | Op-amp OA2 (gain 11) -> ADC. **Measure the zero-current offset at start-up** (datasheet offset is ±30 mV max, the full-scale signal is 30 mV) and subtract it |
| Input | RC PWM 1000-2000 µs (1500 = stop, bidirectional) and DShot300/600 via input capture on `SIG_MCU` (pin 11, 5 V tolerant). Auto-detect the protocol |
| Battery voltage | Read from the BEMF divider of the phase driven **high**, sampled in the PWM on-window (settling ~1-2 µs, estimated; below roughly 8% duty hold the last value). Not readable with the drivers off |
| Safety | `DRV_SD` (pin 9) high = drivers off at reset. Firmware only releases it after self-checks. Signal loss -> stop. Overcurrent, stall, undervoltage. **No temperature sensor and no hardware overcurrent trip:** use a conservative current-over-time limit and a fast overcurrent check in the ADC interrupt |
| Telemetry | Optional UART TX on `TLM` (pin 12, PPS) |
| Bring-up | Follow spec §9: logic board alone with `DRV_SD` high -> verify HO/LO stay low; then dead-time check with no motor; then low-power motor |

## Hardware limits the firmware must work around (spec v0.2)

The sensing is minimal on purpose (see [`docs/PIN_ASSIGNMENT.md`](../docs/PIN_ASSIGNMENT.md)): no battery divider, no neutral star, no NTC. Bench-validate before relying on it: battery reading from the high phase (settling, minimum duty, accuracy), computed-neutral accuracy, op-amp zero offset and clipping, and locked-rotor overcurrent latency on a current-limited supply.

## Layout (to be created)

```
firmware/
  mplabx/        MPLAB X project (config bits, device setup)
  src/           motor control, input decode, protections
  docs/          protocol notes, calibration procedure, test records
```

Safety rule for anyone testing: never enable the gate drivers on a powered power board with a motor and no current limit on the supply.
