# MCU pin assignment: ATmega328P-PU (DIP-28), design B

Pinout checked against the Microchip/Atmel datasheet (docs/datasheets/ATMEGA328P-PU_C33901.pdf, 28PDIP pin diagram). Used by `tools/gen_schematic.py` (`MCU_NETS`) and asserted by `tools/check_netlist.py`. 5 V logic, 16 MHz crystal (the part is rated 20 MHz at 4.5-5.5 V).

| Pin | Function | Net | Note |
|---|---|---|---|
| 1 | RESET/PC6 | `RESET` | R201 10 k pull-up to +5 V, ICSP |
| 2 | PD0/RXD | NC | free |
| 3 | PD1/TXD | `TLM` | telemetry pad P203 |
| 4 | PD2/INT0 | `SIG_MCU` | RC PWM input via R208 1 k / R209 10 k |
| 5 | PD3/OC2B | `CL_IN` | phase C low |
| 6 | PD4 | `SD_MCU` | driver shutdown (R211 pulls up, so SD is asserted in reset) |
| 7, 8, 22 | VCC, GND, GND | `+5V`, `GND` | |
| 9 / 10 | XTAL1 / XTAL2 | `XTAL1` / `XTAL2` | Y201 16 MHz + C220/C221 22 pF |
| 11 | PD5/OC0B | `AL_IN` | phase A low (Timer0) |
| 12 | PD6/OC0A | `AH_IN` | phase A high (Timer0) |
| 13 | PD7/AIN1 | `TRIP` | comparator output from U207B (non-latching) |
| 14 | PB0 | NC | free |
| 15 / 16 | PB1 / PB2 (OC1A / OC1B) | `BH_IN` / `BL_IN` | phase B (Timer1) |
| 17 | PB3 (OC2A / MOSI) | `CH_IN` | phase C high (Timer2), shared with ICSP MOSI |
| 18 / 19 | PB4 / PB5 | `MISO` / `SCK` | ICSP |
| 20 | AVCC | `AVCC` | +5 V through R218 10 R and C218 100 nF (datasheet 1.1.7) |
| 21 | AREF | `AREF` | C219 100 nF |
| 23-25 | PC0-PC2 (ADC0-2) | `BEMF_A/B/C` | phase dividers 10 k / 1 k |
| 26 | PC3 (ADC3) | `OA_OUT` | shunt amplifier |
| 27, 28 | PC4, PC5 | NC | free |

ICSP header J203 (1x6): 1 MISO, 2 +5 V, 3 SCK, 4 MOSI (= `CH_IN`), 5 RESET, 6 GND. MOSI shares the phase-C high input; this is safe because SD is held asserted while the part is in reset.
