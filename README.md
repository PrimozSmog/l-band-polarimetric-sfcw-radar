# L-Band Full-Polarimetric SFCW Radar

Full-polarimetric (HH, HV, VH, VV) stepped-frequency CW radar, 0.5–2.5 GHz, as a three-board stack on a
Red Pitaya STEMlab 125-14. Successor of the single-polarization radar
[l-band-sfcw-radar](https://github.com/PrimozSmog/l-band-sfcw-radar) (same stack mechanics and power board).

- **TX board:** one LMX2594 synthesizer, PA, 20 dB coupler (loopback sample, CAL OUT), PE42520 TX-H / TX-V switch.
- **Dual RX board:** two identical receive channels (filters, cal tap, LNA, ADL5380, passive 90° network at
  5 MHz, AD8130, 15 MHz low-pass) and the LO generation: synth output -> TRF370417 SSB modulator driven by the two
  Red Pitaya DACs -> f + 5 MHz. Low IF (5 MHz): each channel gives one real IF signal, so the two Red Pitaya ADCs
  receive H and V at the same time. Optional loopback calibration (PE42520 switch + splitter).
- **Power board:** unchanged from the base project (12 V in, Red Pitaya 5 V, 12 V up the stack).

## Documents

- `ARCHITECTURE.md` – decisions, block diagram, how it works (phase coherence with one synth).
- `DETAILED_DESIGN.md` – parts, levels, power budget, design review, schematic and layout notes for both boards.
- `CLAUDE.md` – current status and next steps.

## Status (2026-11-30)

| Board | Schematic | PCB |
|---|---|---|
| TX (`TX_board/`) | ERC 0 | DRC 0, parity clean |
| Dual RX (`RX_board/`) | ERC 0 (generated) | DRC 0, parity clean |
| Power (`POWER_board/`) | from base project | from base project |

Not yet reviewed in KiCad; no fab files yet. Renders: `TX_board/tx_top.png`, `RX_board/rx_top.png`.

## Tools

KiCad 10. Everything is scripted in `tools/` (KiCad python for board edits, system python with numpy / scipy
for the routers). Rebuild sequences: `DETAILED_DESIGN.md` sections 7 (TX) and 8 (RX). Manufacturer datasheets
are not in the repository (`datasheets/` is git-ignored).
