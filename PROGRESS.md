# L-Band Polarimetric SFCW Radar — Progress (2026-11-30)

Short design log. Current state and how to continue: `HANDOFF_NEXT.md`. Decisions and values:
`ARCHITECTURE.md`, `DETAILED_DESIGN.md`. Base project: single-polarization radar `l-band-sfcw-radar`.

## Done
- **Architecture** (2026-11-30): full-polarimetric 0.5–2.5 GHz SFCW on the Red Pitaya with only two ADCs:
  low IF (5 MHz), one LMX2594 for TX and LO, LO made by an IQ modulator driven by the Red Pitaya DACs (phase
  coherence without a second synth or SYNC mode), one PA with a TX-H / TX-V switch, two matched RX channels
  with one shared LO, internal loopback + external targets for calibration.
- **Detailed design** (2026-11-30): TRF370417 + THS4521 drivers, PSA4-5043+ LO amp, GP2S1+ splitters, PE42520
  TX and cal switches, RDC-20-252-5WX+ coupler, passive 90° IF network (Hartley), AD8130 + 15 MHz LC low-pass,
  power budget (stack ≈ 1.8 A at 12 V). Critical review: TX blanking for the switch hot-switch limit, LO
  levelling table, layout rules for the 5 MHz baseband vs the 5 MHz IF, clean −4.5 V (TPS7A3301).
- **Schematics**: TX (base sheet + `tools/edit_tx_pol.py`), dual RX (generated, `tools/gen_rxp_schematic.py`),
  both ERC 0. Power board reused unchanged.
- **TX PCB** (rev 0.1): base TX layout kept; bottom-left RF corner reworked (PA → LPF → coupler → PE42520 →
  TX-H / TX-V, coupled port → 6 dB pad → CAL OUT). DRC 0, parity clean. Cal switch moved to RX for space.
- **Dual RX PCB** (rev 0.1): new board, fully scripted (placement, router, finishing). LO section left, RX-H /
  RX-V as translation copies, IF outputs on the top / bottom edges far from the DAC baseband. RX-V moved up to
  clear the J7 socket; three pin swaps in the schematic for clean routing (LO splitter ports, LO balun P/N,
  Q driver polarity). SMAs re-spaced to ≥ 12.5 mm after the user's cable check (CAL IN to the top edge).
  DRC 0, unconnected 0, parity clean.
- Fab files (TX, RX), renders, 1:1 fit print, stack assembly, parts guide (2026-11-30).
- Recheck (2026-11-30): pinouts vs datasheets, coherency, lengths, I/Q balance, stack compatibility. Fixed the
  PE42520 control logic (RX cal off by default again; TX J3 = TX-H). RF bends on RX and TX turned into tangent
  arcs; RX-H summing node shortened. Both boards DRC 0, parity clean.
- 2026-11-30: RX: 3 user LEDs (D3-D5 + 1k R77-R79) on E1 pins 7 / 9 / 11 (DIO2_P / DIO3_P / DIO4_P), high = on;
  same pins and parts as on the SISO radar.

## Decisions
- Board split and stack as the base project; power board unchanged (12 V passes up J7; TX and RX make their
  own rails). RX: three LT3045 rails (LO, RX-H, RX-V) + −4.5 V.
- 50 Ω GCPW 0.38 / 0.25 mm on JLC04161H-7628; short links at the 0.5 mm pitch QFN pins 0.25 mm wide.
- RX inner layers both GND (power on tracks).
- Calibration hardware kept on the boards but optional in use.

## Open
- User review of TX and RX in KiCad; pre-order review of the new footprints; Farnell / Mouser BOMs; fit check.
- Software (FPGA / ARM split, decision 11): sweep sequence, DAC tables, DDC, calibration.
