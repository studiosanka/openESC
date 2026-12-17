# Placement draft (spec v0.4)

`tools/gen_pcb.py` writes `hardware/openesc/openesc.kicad_pcb`: panel outline plus a first placement of all 103 parts. **No tracks, no zones.** It is a starting point for hand placement, not a finished layout.

## Size

| | Width | Length |
|---|---|---|
| Logic half | 60 mm | 56 mm |
| Power half | 60 mm | 68 mm |
| Panel (card build) | 60 mm | 125 mm (55 + 3 snap gap + 67) |

The two halves need not match; only the header pins must align (below). The old 60 x 60 mm halves did not fit these through-hole parts: each TO-220 FET with its tab is 10.5 x 21 mm and the gate-network resistors are 12.7 mm long. Outer corners are filleted 3 mm (the eight outer corners of the two halves). There are no board mounting holes; the FET tab bolts (H101-H106) stay.

## Two-sided placement

- 31 of 103 parts are on the back (mostly bypass caps, the small resistors and diodes of the logic half, and some power-half parts below the FET rows). The placer puts each small part on the nearest free spot to its IC, on either side, and checks that pad holes never clash with any pad on either side (a through-hole pad has copper on both sides). Courtyards only have to clear parts on the same side. This is what puts caps in the channel between a DIP's pin rows on the back.
- Power half back side is used only below the FET rows (y > 50 mm). **Assumption to confirm:** the thermal pad and plate cover the FET rows only. If the plate covers the whole power half, nothing can go on its back.
- Logic back-side parts must stay under about 10 mm tall (stack clearance to the power board, spec section 8).

## Header alignment

The logic board is turned 180 degrees in the plane when stacked. With constants c = (60, HL - 0.5): J101 at (16, 3) mates with J201 at c - (16, 3); J102 at (29, 51.5) mates with J202 at c - (29, 51.5). Both header pairs use the same constants, so all 24 pins line up. J201 and J202 are on the back of the logic half (female sockets, soldered from the top).

## Other choices and rough spots

- Logic half on top, power half below; the snap line is the bottom edge of the logic half and the top edge of the power half. 3 tabs (x = 12, 30, 48 mm, 5 mm wide) with 5 x 0.5 mm mouse-bite holes each, on the logic-side edge.
- Power half: J101 (gate) along the snap edge, three phase rows (hi FET tab left, gate network in the middle, lo FET tab right), then caps, shunt, J102, BEMF dividers and wire pads. Some BEMF divider resistors sit in free gaps among the FET rows because the bottom strip is full; they should be moved by hand.
- Tab bolts H101-H106 replace the stock TO-220 footprint's NPTH (removed in the board file only), so the tab hole is a 3.2 mm PTH tied to the tab net, as the spec asks. Their pad is 4.4 mm and their courtyard is dropped.
- Wire pad positions (BAT left, motor right) are only roughly placed.

## Checks

`python tools/run_checks.py` runs DRC with schematic parity: 0 violations, 0 parity issues (pads, nets and fields match the schematic). The 236 unconnected items are the ratsnest; there is no routing.
Known gaps: silkscreen and library-copy checks are set to ignore in the project until layout is done; no thermal or current-path review of the packed areas has been done; the courtyard bounding boxes are rectangles.
