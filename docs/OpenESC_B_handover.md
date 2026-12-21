# OpenESC "B" redesign: handover

Written 2026-12-21. Goes with `OpenESC_B_draft_BOM_LCSC.csv` (same folder). Read this first, then the CSV.

You are picking up a cost and architecture review of OpenESC (SK-03, Studio Sanka). The human owner is Vincent Santosa. Nothing here has been built or tested. Treat every number below as either **verified** (read live from a source on the date given) or **estimate** (marked). Do not promote an estimate to a fact in any doc.

## 1. Goal

- Target: about **S$30 (US$23.4) per board, buying 5 boards**, all-in (parts, PCB, connectors). The draft BOM gets to about US$23-24 (see section 4).
- Why: the comparison product is the Blue Robotics Basic ESC (BESC30-R3): US$44 (US$35 at 150+), 30 A "depends on cooling", 7-26 V, PWM only (1100-1900 us, 1500 us stop), BLHeli_S. Its bigger sibling, the Basic ESC 500, is US$120-140 for 50 A. Source: bluerobotics.com product pages, read 2026-12-21. S$30 is about 45% below the Basic ESC and is the point of the project; a 30 A THT board at the old design's price (about US$35-40) was not noticeably cheaper.
- Hard constraints from the owner: **through-hole only, DIP footprints** (small, clean, fixable with a soldering iron), non-profit open source, honest status (do not claim anything is built or tested).
- Owner decisions so far: use an **ATmega328P-PU (DIP-28)** instead of the dsPIC (too niche, out of stock at LCSC, US$8.48 each below 200 pcs). **Not** going with the cheaper "C" variant (IRF3205 MOSFETs). A socketed MCU module (ESP32, Blue Pill) was rejected because it is bulkier and less clean.
- **Decided (owner, 2026-12-21): one board, two builds.** The layout carries **12 MOSFET footprints**: the **30 A build populates 6 (Q101-Q106) and leaves 6 (Q107-Q112) DNP**; the **50 A build populates all 12** (two in parallel per switch). Everything that scales with FET count follows the same rule (gate resistors, gate turn-off diodes). The CSV has "Fit at 30 A" and "Fit at 50 A" columns, and a quantity column for each build.
- Still to decide: the hardware overcurrent trip and a thermistor from the start (my recommendation, see section 3), and the 50 A shunt (section 3, point 9).

## 2. What changed vs `OpenESC_card_BOM_LCSC.csv`

| Item | Was | Now | Why |
|---|---|---|---|
| MCU | dsPIC33EP64MC202-E/SP, C647284 | ATmega328P-PU, C33901 | price, mainstream, DIP |
| MOSFETs x6 | IRFB3206PBF, C2642 | IRFB4110PBF, C2650 | cheaper at 10+, and IRFB3206PBF is reported Last Time Buy |
| 3.3 V regulator | LD1117V33 | L7805CV (C111887) | the AVR needs 4.5 V or more at 16 MHz |
| Clock | internal | 16 MHz HC-49S crystal + 2 x 22 pF | NEW |
| 10 uF ceramics x13 | about US$0.32 each | 10 uF 50 V electrolytic x12 (C88726, about US$0.05) | saves about US$3.50 per board. They were the third-largest cost line |
| 100 nF, 10 R, 10 k | C600235, C57437, C57436 | C5632437, C2903235, C172967 | those three had 0 stock |
| 470 uF 50 V bulk x2 | missing from the card/stack BOM | restored (C2972615) | it was in the older `ESC_BOM_LCSC.csv` and a 30 A bridge needs it |

Unchanged: IR2110PBF x3, L7812CV, UF4007 x9, P6KE33A, 1 k resistors, 1 mOhm shunt.

## 3. Schematic and layout work this implies (nothing is done yet)

1. **MCU swap.** Re-do the MCU sheet for the ATmega328P-PU: VCC/AVCC/AREF decoupling (3 x 100 nF), reset pull-up, crystal, 6-pin ICSP (J203). Remove the dsPIC VCAP capacitor. Recount decoupling caps: the BOM still carries the dsPIC counts.
2. **5 V ADC.** The back-EMF dividers, battery divider and shunt amplifier were scaled for a 3.3 V ADC. Re-scale for 5 V. Sensorless zero-crossing on AVR is usually done with the analog comparator plus the ADC mux: decide the sensing scheme.
3. **PWM pins.** The AVR has six PWM outputs (OC0A/B, OC1A/B, OC2A/B), enough for 3 high + 3 low. Check that Timer1 can run PWM and still do input capture (ICP1) for the throttle signal. Otherwise use a pin-change interrupt. This is an open question.
4. **No hardware dead-time and no PWM fault pin on this MCU.** Both must come from the board:
   - Add a **hardware overcurrent trip**: shunt amplifier into a comparator wired to the **SD (shutdown) pins of the IR2110s**, with a latch. It must work with the MCU hung. The old design had firmware-only protection (see "limits" on the OpenESC site page).
   - Add **pull-downs on every IR2110 HIN/LIN input** and keep SD asserted until firmware releases it. During boot or reset the AVR pins float, and a high and a low switch conducting together destroys the bridge.
   - Dead-time can be in firmware if the PWM is non-synchronous (one FET chops, the other freewheels through its body diode). Body-diode loss is large at 30 A, so decide between synchronous (needs dead-time logic or timer tricks) and non-synchronous, and measure.
5. **Copper.** Recommended: **2-layer, 2 oz**, top and bottom as parallel power copper, stitched with dozens of vias (about 1 A per 0.3 mm via), open solder mask and flood with solder on the hottest paths. IPC-2221 rough numbers for 30 A at a 20 C rise: about 10 mm wide on 2 oz outer, about 22 mm on 1 oz outer, about 56 mm on 1 oz inner, about 110 mm on 0.5 oz inner. So stitched inner layers on a standard 4-layer board do very little. Use 4-layer only if shunt and back-EMF noise needs a ground plane. Estimates, not simulated.
6. **Stack build.** 2.54 mm headers carry about 3 A per pin: they can carry signals only. Battery and motor current must stay on the power board.
7. **Connectors.** A 5.08 mm screw terminal is not rated for 30 A. Use XT60 or solder pads for 10 AWG wire. These lines are still "NOT PRICED" in the CSV.
8. **12 FET footprints (30 A = 6 fitted, 50 A = 12 fitted).** Design for the 50 A case, then DNP:
   - Each paralleled FET gets **its own gate resistor** and gate turn-off diode (never share one). Keep the gate, source and drain paths symmetrical so the current shares.
   - Each IR2110 then drives two gates. At 50 A the existing 10 Ohm gate resistors may exceed the IR2110's 2 A peak output (12 V / 10 Ohm = 1.2 A per FET, 2.4 A for two): the value probably rises. Set it with a scope. The 10 uF bootstrap capacitors are very likely still fine.
   - **Copper at 50 A:** the same IPC-2221 rule of thumb gives about 21 mm of 2 oz outer copper per path, tight on a 60 mm board. The DNP footprints must not break the 30 A current paths: confirm by looking at the layout with them empty.
   - The 30 A build must be safe with the 6 footprints empty, with nothing floating on the unused gates. DNP footprints leave no gate to float, but check the schematic so a missing FET cannot leave a gate network wrong.
9. **Shunt at 50 A.** The 1 mOhm 3 W shunt dissipates about 2.5 W at 50 A (83% of its rating), too hot. Paralleling two halves the sense voltage to 25 mV, below the +-30 mV op-amp offset already flagged on the site, so the amplifier gain and the trip level must change. Open design question: higher-power single shunt or a different sense scheme. Not priced.
10. **Thermal simulation** is still marked "not started" on the site. Run it before quoting any current rating. Blue Robotics themselves word it "depends on cooling".

## 4. Cost: what is verified and what is not

Prices were read live from LCSC on 2026-12-21 via the unauthenticated endpoint `https://wmsc.lcsc.com/ftps/wm/product/detail?productCode=Cxxxxx` (returns price ladder, MOQ, stock). The LCSC search endpoint is blocked (403). **DigiKey returns 403 and Mouser sits behind Akamai** for automated requests: any DigiKey/Mouser figure comes from search-result snippets across mixed regions and dates and is indicative only.

LCSC parts, **verified**: 1 board US$27.75, **5 boards US$18.05 per board (US$90.24 total)**, 20 boards US$14.41 per board. MOQs are applied (see the CSV). Add, **estimates**: PCB about US$4 per board for 5, connectors US$1-2 per board. Total about US$23-24 (S$30-31) at 5 boards, at US$1 = S$1.28.

**50 A build, LCSC parts, verified:** 1 board US$32.32, **5 boards US$20.95 per board**, 20 boards US$18.07. That is the 30 A BOM plus six more IRFB4110, six 10 Ohm resistors and six UF4007 per board. It does **not** include the shunt change, extra bulk capacitors or heavier connectors (XT90 or 8-10 AWG pads), so add about US$3-5 for those and a likely larger PCB: my rough estimate for a 50 A board is about US$29 (S$37) at 5 boards. Estimate only.

Not priced: connectors, LED, sockets, heatsink plate, signal and ICSP headers. The bulk-capacitor count (2 x 470 uF) is only the old BOM's number: size it from the ripple current.

Supplier findings (snippets, unverified, check live):
- dsPIC33EP64MC202-E/SP: LCSC US$8.48 at 1 up to 199 pcs (US$3.28 at 200), 0 stock. Octopart about US$3.43, Mouser -E/MM (QFN) US$3.35 at 1. Only relevant if the dsPIC comes back.
- IRFB3206PBF: DigiKey marks it **Last Time Buy** (date 31 May 2026 on the AU site). IR2110PBF is marked **not recommended for new designs**. LCSC is cheaper than DigiKey for both, about half. **Both are lifecycle risks for a through-hole-only design.** Verify and decide whether a second source or a different driver is needed.
- ATmega328P-PU: LCSC 0 stock today; Microchip lists about US$2.10.

## 5. DShot: decision needed

Analysis only, not tested on hardware. At 16 MHz one cycle is 62.5 ns. DShot150 is 107 cycles per bit, DShot300 is 53 cycles, DShot600 is 27 cycles, and the AVR has no DMA. DShot600 is not realistic. DShot300 means a hand-written assembly decode with interrupts off for about 53 us, which stalls the sensorless commutation timing (a step is about 200 us at 50,000 eRPM). DShot150 is tight but conceivably doable. I found no AVR ESC firmware that decodes DShot (SimonK/tgy are PWM and OneShot).

Recommendation given to the owner: **ship RC PWM only (1000-2000 us)**, describe DShot150 as "possible, not planned". You lose the DShot CRC's noise immunity, telemetry and commands, and flight-controllers that only speak DShot; you gain much simpler firmware and a nearly free CPU for back-EMF sensing. The Blue Robotics ESC is PWM only too. Mitigate in firmware: reject pulses outside 900-2100 us, require two matching frames, cut the motor after about 100 ms without a valid signal.

## 6. Things you should check before building on this

- ATmega328P-PU at 16 MHz needs 4.5-5.5 V (datasheet: 20 MHz range is 4.5-5.5 V). Confirm.
- Sensorless startup on an 8-bit 20 MHz AVR has been done (Electronoobs, tgy/SimonK on ATmega8), but I did not see it proven at 30 A. **First bench test: sensorless startup and running on a small motor at low current**, before committing the 30 A board.
- IRFB4110PBF: the LCSC listing says 100 V, 180 A, but a datasheet listing says 120 A and 4.5 mOhm. Check the real datasheet for Rds(on).
- The 10 uF electrolytics replace ceramics on the bootstrap capacitors, IR2110 VCC and regulator pins. Confirm the ESR and the bootstrap charge are acceptable (pair with the 100 nF ceramics, check the bootstrap sizing).
- Crystal load capacitance (the 22 pF value) depends on the crystal datasheet and board capacitance.

## 7. Website: do not edit it from this folder

The public site is a separate repo (Studio Sanka Website, Astro). Its OpenESC pages (`src/data/openesc.ts`, `src/pages/openesc/index.astro`) currently say: **30 A, dsPIC33EP64MC202-E/SP, DShot300/600, "3S-6S LiPo", "no hardware overcurrent trip"**, and that nothing is built. Once the owner confirms the B design, those specs need changing (MCU, DShot line, the hardware-trip limit, price). Tell the owner; they will do the edit or ask for it. The site also carries a "build at your own risk" notice and an honest-status rule: anything not built or tested is labelled. Keep that standard in any doc you write.

## 8. Questions for the owner

1. ~~30 A only, or 50 A?~~ Decided: 12 FET footprints, 6 DNP for 30 A, all populated for 50 A. Open: the 50 A shunt and sensing (section 3, point 9).
2. Synchronous or non-synchronous PWM on the AVR (efficiency vs complexity)?
3. 2-layer 2 oz, or 4-layer? (My recommendation: 2-layer, 2 oz.)
4. Is RC PWM only acceptable? (My recommendation: yes.)
5. Supply: are you willing to depend on IR2110 and IRFB4110 given the lifecycle flags?

## 9. Files

- `OpenESC_B_draft_BOM_LCSC.csv`: the draft BOM, rewritten on 2026-12-21 for the two builds. Column 1 is the LCSC part number; columns 2 and 3 are the **5-board order quantity for the 30 A and 50 A builds** (shown on the first line of each part code only, because the FET footprints Q101-Q106 and Q107-Q112 share one part number, one MOQ and one price tier). "Fit at 30 A / 50 A" says what is populated per board. The last rows give the totals for 1, 5 and 20 boards for each build. Lines with `TBD` and "NOT PRICED" have no LCSC part yet. If you upload the CSV to LCSC's BOM tool, use only the columns you need and delete the rest.
- Existing, unchanged: `hardware/bom/OpenESC_card_BOM_LCSC.csv`, `OpenESC_stack_BOM_LCSC.csv`, `ESC_BOM_LCSC.csv` (older, has the bulk caps and the LED).
