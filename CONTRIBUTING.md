# OpenESC: Usage & Contribution Policy

## Licences

OpenESC uses three licences:

| Files | Licence |
|---|---|
| Firmware and software (`firmware/`, `tools/`) | Apache 2.0, see `LICENSE` |
| Hardware design files (`hardware/`) | CERN-OHL-S-2.0, see `hardware/LICENSE` |
| Documentation (`docs/`) | CC-BY-4.0, see `docs/LICENSE` |

## Using the hardware designs

The KiCad schematics and PCB files are licensed under CERN-OHL-S-2.0 (strongly reciprocal). In plain terms:

- You may build, modify and manufacture hardware from these designs.
- If you distribute or sell products based on them, you must make the complete design source available under the same licence and keep all copyright and attribution notices, including the Studio Sanka copyright.
- Derivative hardware designs must also be released under CERN-OHL-S-2.0.

As a community norm we also ask that any manufactured or sold product visibly credit **Studio Sanka** on the product, packaging or listing.

## Third-party library data

`hardware/lib/` contains symbols and footprints converted from LCSC/EasyEDA component data (`lcsc_raw/` holds the unmodified API responses). They are not covered by our licences, and we have not verified their terms. `docs/datasheets/` holds manufacturers' PDFs for reference; they remain the property of their owners.

## Using the firmware

Apache 2.0: use, modify and incorporate it, including in commercial or closed-source products, subject to the licence terms.

## Contributions

This repository is maintained by Studio Sanka members and is not accepting external pull requests at this time.

## Safety

This is a high-current power device (up to 40 A, 25 V). It is unfinished and untested. Use a current-limited supply for first power-up, never energise the gate drivers with a motor connected and no current limit, and treat every board as unverified until you have measured it.
