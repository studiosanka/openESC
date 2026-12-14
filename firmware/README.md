# OpenESC firmware

Firmware for the dsPIC33EP64MC202 on the OpenESC board. **Not started.** This folder holds the plan and the layout so the work has a home. Licence: Apache-2.0 (see the root `LICENSE`).

## Plan

| Item | Choice |
|---|---|
| Toolchain | MPLAB X IDE + XC16 compiler (free tier is enough for a first version). Project files go in `firmware/mplabx/` |
| Programmer | PICkit 4/5 or MPLAB Snap on the 6-pad **J203** (1 MCLR, 2 +3V3, 3 GND, 4 PGED, 5 PGEC). Config bits must select the **PGEC2/PGED2** pair: `#pragma config ICS = PGD2` |
| Clock | Internal FRC + PLL to 70 MIPS, no crystal (pins 9/10 are GPIO) |
| Motor control | Sensorless six-step (trapezoidal) first. Three complementary PWM pairs (PWM1/2/3), hardware dead time register, start at ~1 µs and tune on a scope |
| Back-EMF | ADC sampled in sync with the PWM (PWM-triggered conversion), `BEMF_A/B/C` on AN3/AN4/AN5; zero-crossing against the neutral computed in firmware |
| Current | Op-amp OA2 (gain 11) -> ADC. **Measure the zero-current offset at start-up** (datasheet offset is ±30 mV max, the full-scale signal is 30 mV) and subtract it |
| Input | RC PWM 1000-2000 µs (1500 = stop, bidirectional) and DShot300/600 via input capture on `SIG_MCU` (pin 11, 5 V tolerant). Auto-detect the protocol |
| Safety | `DRV_SD` (pin 9) high = drivers off at reset. Firmware only releases it after self-checks. Signal loss -> stop. Overcurrent, stall; undervoltage and over-temperature only if the analog pin issue is resolved |
| Telemetry | Optional UART TX on `TLM` (pin 12, PPS) |
| Bring-up | Follow spec §9: logic board alone with `DRV_SD` high -> verify HO/LO stay low; then dead-time check with no motor; then low-power motor |

## Blocker before firmware can use all sensors

The 28-pin MCU has six analog inputs; the current hardware leaves `VBAT_SNS`, `TEMP` and `BEMF_N` without a pin. See [`docs/PIN_ASSIGNMENT.md`](../docs/PIN_ASSIGNMENT.md). Undervoltage and temperature protection depend on that decision.

## Layout (to be created)

```
firmware/
  mplabx/        MPLAB X project (config bits, device setup)
  src/           motor control, input decode, protections
  docs/          protocol notes, calibration procedure, test records
```

Safety rule for anyone testing: never enable the gate drivers on a powered power board with a motor and no current limit on the supply.
