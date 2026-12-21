# Datasheet verification (design B, v0.6)

Datasheets are in `docs/datasheets/`. "Verified" = read against the datasheet (text or rendered page); nothing here is bench-tested.

| Item | Result |
|---|---|
| ATmega328P-PU pinout, DIP-28 | Matches 28PDIP diagram; 20 MHz at 4.5-5.5 V, so 16 MHz at 5 V is in range |
| ATmega AVCC | Datasheet: connect to VCC through a low-pass filter if ADC used. Added R218 10 R + C218 100 nF; AREF has C219 100 nF |
| IR2110 inputs at VDD = 5 V | Figs 12B/13B: VIH max about 3.5 V, VIL min about 2 V. AVR 5 V outputs are compatible. SD network gives about 3.9-4.0 V (marginal, acceptable) |
| IRFB4110 | RDS(on) 3.7 mOhm typ / 4.5 max, ID 180 A (silicon) / 120 A (wire-bond limited), VGS +-20 V, Qg 150-210 nC, pins G D S. Resolves handover section 6 |
| L7805CV | Pins 1 IN, 2 GND, 3 OUT, tab GND. Dropout 2 V; 12 V in is fine. Minimum load 5 mA (the logic provides it) |
| L7812CV | Same pinout as L7805; input from VBAT (3S-6S max 25.2 V is within its 35 V rating) |
| Crystal C7500566 (HC-49US 16 MHz) | CL 20 pF, ESR <= 40 ohm. 2 x 22 pF gives about 11 pF + stray, about 16 pF: slightly low, a small frequency offset. Fuses must select an external full-swing crystal. Datasheet is image-only, read as an image |
| 10 uF 50 V electrolytic (Rubycon YXF) | 5 mm diameter, lead pitch 2.0 mm; footprint pad 1 = +. Symbol pin 1 = + |
| EasyEDA DIP-28 footprint | Row spacing 8.0 mm; datasheet package 28P3 is 7.62 mm. Replaced by stock `Package_DIP:DIP-28_W7.62mm` |
| Hardware OC trip (U207B) | Design choice, not from the handover. Threshold about 41 A (0.4545 V / (11 x 1 mOhm)). Non-latching |
| LM358P (U207) | **Not verified**: no LCSC code found and no datasheet in the repo. Confirm single-supply input range (to V+ - 1.5 V) and output swing, which matter at 0.33 V signals near ground |
| Not re-verified | UF4007, P6KE33A, SBH shunt, 100 nF, 22 pF, resistors: unchanged from the earlier review |
