# Placement draft (spec v0.3)

`tools/gen_pcb.py` writes `hardware/openesc/openesc.kicad_pcb`: panel outline plus a first placement of all 111 parts. **No tracks, no zones.** It is a starting point for hand placement, not a finished layout.

## What the draft shows

- **The 60 x 60 mm halves in the spec do not fit these through-hole parts.** Each TO-220 FET with its tab is 10.5 x 21 mm and the axial gate-network parts are 12.7 mm long, so the six FETs and their gate networks alone take about 60 x 45 mm. The bulk caps, shunt, five wire pads, BEMF dividers and J102 need another 30+ mm. The logic half (MCU 36 x 11 mm, three IR2110, two regulators, about 35 small parts) is similar. The draft uses **60 x 100 mm per half** (panel 60 x 205 mm with the 5 mm snap gap); both halves are equal so mounting holes and headers line up. Much of that is slack from the quick packing; a hand layout should recover some.
- Spec section 0 still says 60 x 60 mm and about 60 x 125 mm. **That is not changed yet; it needs your decision** (options: accept ~60 x 100 halves, widen the board, use vertical-mount passives, or a smaller FET package).
- Tab bolts H101-H106 replace the stock TO-220 footprint's NPTH (removed in the board file only), so the tab hole is a 3.2 mm PTH tied to the tab net, as the spec asks. Their pad is 4.4 mm, their courtyard is dropped.

## Layout choices

- Logic half on top, power half below; the snap line is the bottom edge of the logic half and the top edge of the power half. 3 tabs (x = 12, 30, 48 mm, 5 mm wide) with 5 x 0.5 mm mouse-bite holes each, on the logic-side edge.
- Power half: J101 (gate) along the snap edge, then three phase rows (hi FET tab left, gate network in the middle, lo FET tab right), then caps, shunt, BEMF dividers and wire pads, J102 along the far edge.
- Logic half: J202 and the MCU at the top, regulators and small parts in the middle, three IR2110 in a column with their bootstrap parts at the bottom next to J201.
- J201/J202 are on the **back** (female sockets, soldered from the top) at the point-reflected positions of J101/J102. In the stack build the logic board is **turned 180 degrees in the plane** when it is mated, so its header positions match the power board's.
- Passives are grouped by function, not yet placed pin-by-pin next to their IC. Expect to rework this by hand.

## Checks

`python tools/run_checks.py` runs DRC with schematic parity: 0 violations, 0 parity issues (pads, nets and fields match the schematic). The 236 unconnected items are the ratsnest; there is no routing.
Known gaps: silkscreen and library-copy checks are set to ignore in the project until layout is done; no thermal or clearance review of the packed areas has been done.
