# OpenESC firmware

Firmware for the ATmega328P-PU on the OpenESC board (design B). **Not started.** This folder holds the plan. Licence: Apache-2.0 (see the root `LICENSE`).

## Plan

| Item | Choice |
|---|---|
| Toolchain | avr-gcc / PlatformIO or Microchip Studio; plain register-level C is recommended for the PWM and ADC timing. Project files go in `firmware/` |
| Programmer | Any AVR ISP on **J203** (1 MISO, 2 +5V, 3 SCK, 4 MOSI, 5 RESET, 6 GND). MOSI is shared with `CH_IN`; this is safe because `SD_MCU` is pulled up (drivers off) while the MCU is in reset |
| Clock | 16 MHz crystal Y201. Set the fuses for an **external full-swing crystal**. The 22 pF load capacitors give about 16 pF effective against the crystal's 20 pF, so expect a small frequency offset |
| Motor control | Sensorless six-step first. Timer0 = phase A (OC0A high, OC0B low), Timer1 = phase B (OC1A, OC1B), Timer2 = phase C (OC2A, OC2B). The IR2110 has no dead-time generator: **firmware must insert dead time** (the AVR timers do not do it in hardware) |
| Back-EMF | `BEMF_A/B/C` on ADC0-2 (ratio 1/11, max about 2.4 V at 6S). Sample in the PWM on-time or off-time; zero crossing against a firmware-computed neutral |
| Current | `OA_OUT` on ADC3 (gain 11 on 1 mOhm: 0.33 V at 30 A). Measure the zero-current offset at start-up and subtract it |
| Hardware trip | `TRIP` (PD7) is the comparator output (non-latching, about 41 A). It also forces `DRV_SD` in hardware. Firmware should read it and latch the fault |
| Shutdown | `SD_MCU` (PD4): high = drivers off; reset default is off (pull-up). Release only after self-checks |
| Input | RC PWM 1000-2000 us on `SIG_MCU` (INT0 or timer capture). DShot is not supported on this MCU |
| Telemetry | Optional UART TX on `TLM` (PD1) |

Safety rule: never enable the gate drivers on a powered power board with a motor and no current limit on the supply.
