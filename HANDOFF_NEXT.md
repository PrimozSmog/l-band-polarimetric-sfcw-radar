# Handoff — next session (updated 2026-11-30, end of session 2)

Current state of the project. `PROGRESS.md` has the short design log; `ARCHITECTURE.md` and
`DETAILED_DESIGN.md` hold every decision and value. Trust the datasheets (`datasheets/` and the base
project's `datasheets/`, both git-ignored) and the generators in `tools/`.

## Where we are

| Board | Schematic | PCB | Fab files + BOM |
|---|---|---|---|
| Dual RX (`RX_board/`, rev 0.1) | ERC 0 (generated, `--check` OK) | DRC 0, parity clean | `RX_board/fab/` (KiCad BOM; no Farnell BOM yet) |
| TX (`TX_board/`, rev 0.1) | ERC 0 | DRC 0, parity clean | `TX_board/fab/` (KiCad BOM; no Farnell BOM yet) |
| Power (`POWER_board/`, rev 0.1) | from the base project, unchanged | unchanged | `POWER_board/fab/` (copied from the base project, incl. Farnell BOM) |
| Software (LMX2594 sequence, DAC tables, DDC) | not started | | |

Renders: `docs/img/` (top / iso of each board, stack). 1:1 fit print: `docs/fit_check_1to1.pdf`.
3D stack: `STACK_assembly/` (Alt+3 in KiCad; the board STEPs are generated, git-ignored).
Parts guide: `docs/component_guide.html`.

Remaining DRC warnings are intended: lib_footprint_mismatch on J7/J8/J9 (holes changed to 1.1 mm), SMA / switch
silk outlines touching nearby pads on RX (clipped by the fab).

## Open items (found this session, not blocking)
- Farnell / Mouser codes for TX and RX not looked up (incl. the yellow user LED Würth 150060YS75000).
- RX silk: a few reference designators hidden for lack of space (D3, D4, U17 and some passives); cosmetic.
- README links to the base repo `l-band-sfcw-radar`, which is private (404 for others).
- SISO radar (base repo, not this one): LMX2594 OUTA pair on its TX board is 0.35 mm out of length match
  (pre-existing); optional fix.

## Next steps
1. **User review of TX and RX in KiCad** (not done yet). On RX look first at the long B.Cu runs (CAL_EN, supplies),
   the two IF summing networks and the GCPW around the ADL5380s. Close the editor before scripts touch a board.
2. Pre-order review as in the base project: datasheets vs footprints of the new parts (TRF370417 EP 2.45 mm vs
   footprint 2.5 mm, PE42520, GP2S1+ DQ1225, RDC-20 TT2315, TPS7A3301), voltage ratings, via-in-pad.
3. Farnell / Mouser BOMs for TX and RX (order codes, not invented: look them up). Mini-Circuits parts and
   Samtec sockets early (slowest).
4. Print the fit check 1:1 and try it on the Red Pitaya (E1/E2 pins, J7, SMA positions vs the TX SMAs).
5. Order: JLC, 4 layers, 1.6 mm, **JLC04161H-7628** (50 Ω widths depend on it), ENIG. Regenerate fab files after
   any change: `sh tools/export_fab.sh RX` / `TX`.
6. Software (notes below), then bring-up: power board → Red Pitaya → TX (rails, SPI, lock, PA off/on, switch) →
   RX (rails, LO level table, loopback).

## System (decided, do not re-litigate)
- Stack as the base project: Red Pitaya → power (18.63 mm) → TX (8.51 mm) → RX (8.51 mm). Same outline, M3 holes,
  E1/E2 and J7 coordinates on every board (base `HANDOFF_NEXT.md`, "System").
- One LMX2594 on TX. TX = OUTA → PA → LPF → 20 dB coupler → PE42520 (TX-H / TX-V). LO = OUTB → coax → RX.
- RX: TRF370417 IQ modulator driven by the Red Pitaya DACs makes LO = f + 5 MHz; GP2S1+ splits it to two
  ADL5380s; per channel a passive 90° network (976 Ω / 33 pF) makes one image-rejected 5 MHz IF → AD8130 →
  15 MHz LC low-pass → Red Pitaya IN1 (H) / IN2 (V).
- Loopback: TX CAL OUT (always on, ≈ −4.5 dBm) → coax → RX CAL IN → PE42520 (CAL_EN low = off = RF2 50 Ω, high =
  on = RF1) → GP2S1+ → 1k taps at the LNA inputs. Optional: leave CAL IN open, CAL_EN low, terminator on TX CAL OUT.
- PE42520 logic (LS = 0): CTRL low → RF2, high → RF1. TX: TX_POL low (default) = J3 TX-H, high = J1 TX-V.
- Red Pitaya pins: E1 pin 5 PA_EN, 6 LMX CE, 8 TX_POL (DIO2_N, low = TX-H), 10 CAL_EN (DIO3_N, low = cal off), 7 / 9 / 11 user LEDs
  on RX (DIO2_P / DIO3_P / DIO4_P, high = on; same pins on the SISO radar); E2 3–6 SPI.
- RF tracks: 50 Ω GCPW, all bends tangent arcs (`tools/route/rf_fillet.py`).
- 12 V supply: stack ≈ 1.8 A at 12 V; 12 V / 3 A supply.
- RX SMAs ≥ 12.5 mm apart (cable nut + wrench). RX left-edge SMAs sit ≈ 10 mm above the TX SMAs.

## Software notes
- Per step: SPI retune → VCO calibration (full assist, 25–40 µs) → dwell A (10 µs) → OUTA_PD = 1 → TX_POL
  toggle → 10 µs settle → OUTA_PD = 0 → dwell B. Alternate H,V / V,H every step (PE42520 25 kHz switching
  limit). Never switch TX_POL with OUTA on (20 dBm hot-switch limit). One fixed sequence for calibration and
  measurement.
- f_IF = 5 MHz = 125 MHz / 25: DAC cos/sin and DDC are exact 25-point tables; dwell = integer number of 5 MHz cycles.
- **Q sign:** the Q pair is crossed at the TRF370417 (layout) → use −sin on OUT2 for LO = f + 5 MHz. If the IF
  network selects the wrong sideband anyway, flip the sin sign again. No hardware change.
- LO level table per frequency step (DAC amplitude): ≈ 0 dBm at each ADL5380 over 0.5–2.5 GHz (PSA4-5043+ gain
  slope ≈ 10 dB). Measure once at bring-up.
- Background ("dark") measurement per step: PA off, cal off, same DAC table → subtract (coherent 5 MHz leakage).
- LMX OUTB_PWR drives the TRF370417 LO input (nominal +4 dBm). Keep OUTA_PWR / OUTB_PWR fixed.
- LO phase at both ADL5380s is inverted by the layout (balun P/N crossed): same on H and V, removed by calibration.

## Known, accepted
- TRF370417 footprint EP 2.5 mm vs datasheet 2.45 mm (check in the pre-order review).
- RX-H and RX-V are translation copies; the Q (H) / I (V) outputs reach their 90° network on B.Cu; RX-V's Q pair
  has one B.Cu hop. Differences are constant and calibrated.
- The TX-V path (J1) has two vias more than TX-H (J3) on the TX board; external-target calibration covers it.
