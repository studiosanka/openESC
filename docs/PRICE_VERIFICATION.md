# Price claims in OpenESC_B_handover.md: verification

Run `python tools/verify_prices.py` (live LCSC product-detail API). Checked on 2026-12-21.

**Reproduced from live LCSC data:** every unit price, MOQ and stock figure in `hardware/bom/OpenESC_B_draft_BOM_LCSC.csv` (one stock figure differs trivially: C88726 179010 in the CSV, 178990 live), and the totals:

| Build | 1 board | 5 boards | 20 boards |
|---|---|---|---|
| 30 A | US$27.75 (CSV total row says 27.74, rounding) | US$90.24 (US$18.05 each) | US$288.16 (US$14.41 each) |
| 50 A | US$32.32 | US$104.77 (US$20.95 each) | US$361.35 (US$18.07 each) |

**Differences and caveats**
- The CSV "unit price" column is at the 50 A quantity only. For the 30 A build the FET is US$0.8757 at qty 30, not 0.6720; the totals use the right ladder.
- Not in the CSV, so not verified: PCB (about US$4/board), connectors (US$1-2), Microchip's US$2.10 for the ATmega. These are estimates.
- Our schematic adds parts the draft BOM does not list (trip comparator, shunt amplifier, pull-downs, SD diodes, AVCC resistor), about US$0.5-1 per board, and the LM358P DIP-8 has no LCSC code yet.
- Live LCSC: ATmega328P-PU 0 stock at US$2.4932; dsPIC C647284 0 stock (US$8.4752 at 1, US$3.2799 at 200).
- S$ conversion: handover uses 1.28; snapshots range 1.279-1.34. At US$23-24 per board that is S$30-31 at 1.28 but S$31-32 at 1.34.
- Comparison claims (web search snippets only, indicative): Blue Robotics BESC30-R3 is US$44.00 for 1-9 units and US$35.20 at 150+ (handover says "US$35"), plus a US$5.28 tariff surcharge; Basic ESC 500 about US$120-140.
- Parts status: DigiKey lists IRFB3206PBF as Last Time Buy (2026-05-31); IR2110PBF is "Not For New Designs" at DigiKey and Microchip USA. No official Infineon status page was found.
