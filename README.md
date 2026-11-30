# L-Band Full-Polarimetric SFCW Radar for the Red Pitaya

A **full-polarimetric (HH, HV, VH, VV) stepped-frequency continuous-wave (SFCW) radar front end,
0.5–2.5 GHz**, built as a stack of 95 × 60 mm boards on top of a **Red Pitaya STEMlab 125-14**
(original or Gen 2). It is the successor of the single-polarization
[l-band-sfcw-radar](https://github.com/PrimozSmog/l-band-sfcw-radar): same stack, same power board,
new TX board and a new dual-channel RX board. The Red Pitaya programs the synthesizer over SPI, switches
the TX polarization, drives the LO modulator with its two DACs and samples the two receive channels
(H and V) on its two fast ADC inputs at the same time.

![Stack on a Red Pitaya](docs/img/stack_iso.png)

| Power board | TX board | Dual RX board |
|---|---|---|
| ![Power board](docs/img/power_iso.png) | ![TX board](docs/img/tx_iso.png) | ![RX board](docs/img/rx_iso.png) |

Status (2026-11-30): all three boards are designed, routed and DRC-clean (TX and RX: DRC 0, schematic
parity clean; power board unchanged from the base project). Gerbers and BOMs are in each board's
`fab/` folder. Not reviewed in KiCad yet, no boards built, software not written. Notes:
[`PROGRESS.md`](PROGRESS.md), [`HANDOFF_NEXT.md`](HANDOFF_NEXT.md); every decision and value:
[`ARCHITECTURE.md`](ARCHITECTURE.md), [`DETAILED_DESIGN.md`](DETAILED_DESIGN.md). What every part does:
[`docs/component_guide.html`](docs/component_guide.html).

---

## System overview

### Block diagram

```mermaid
flowchart TB
    RP["<b>Red Pitaya STEMlab 125-14</b><br/>SPI · GPIO · 2× DAC · 2× ADC"]
    TX["<b>TX board</b><br/>LMX2594 synthesizer + PA<br/>TX-H / TX-V switch"]
    RX["<b>Dual RX board</b><br/>IQ-modulator LO<br/>2 receive channels (H, V)"]
    TXH(("TX-H<br/>antenna"))
    TXV(("TX-V<br/>antenna"))
    RXH(("RX-H<br/>antenna"))
    RXV(("RX-V<br/>antenna"))

    RP -- "SPI (frequency steps)<br/>GPIO (PA on/off, TX_POL)" --> TX
    TX --> TXH
    TX --> TXV
    TX -- "LO (synth f)" --> RX
    TX -. "CAL OUT (optional loopback)" .-> RX
    RP -- "DAC cos / sin 5 MHz" --> RX
    RP -- "GPIO CAL_EN" --> RX
    RXH -- "echo" --> RX
    RXV -- "echo" --> RX
    RX -- "IF-H / IF-V 5 MHz" --> RP
```

### How it works

- **One synthesizer.** TX (LMX2594 output A) and LO (output B) come from the same VCO. On the RX board a
  TRF370417 IQ modulator, driven by the two Red Pitaya DACs at 5 MHz, shifts the LO to f + 5 MHz. The IF
  phase is then set by the DAC phase, i.e. by the same clock that samples the ADCs, so the random phase of
  the synthesizer after every frequency step cancels. No second synthesizer, no SYNC mode.
- **Low IF, 5 MHz = 125 MHz / 25.** The Red Pitaya has only two ADCs, so each receive channel delivers one
  real IF signal instead of I and Q. A passive 90° network (one R and one C per polarity) combines the
  ADL5380's I and Q outputs and rejects the image band (Hartley receiver). I/Q is formed digitally.
- **Polarizations.** TX-H / TX-V are switched by a PE42520 after the PA at every frequency step (both
  states measured before the synthesizer retunes). RX-H and RX-V are received at the same time with one
  shared LO, so HH, HV, VH and VV share all phase terms except the path differences, which calibration
  removes.
- **Calibration.** External targets (trihedral, dihedral 0° / 45°) for the full polarimetric calibration,
  plus an optional internal loopback (TX coupler sample → RX cal switch → both LNA inputs) for drift and
  H/V balance.

### TX signal chain

```mermaid
flowchart LR
    REF["50 MHz<br/>TCXO"] --> PLL["LMX2594<br/>PLL + VCO"]
    PLL -- OUTA --> B1["balun"] --> PA["PHA-1H+<br/>amplifier"] --> F1["low-pass<br/>2.5 GHz"] --> CPL["coupler<br/>20 dB"] --> SW["PE42520<br/>SPDT"]
    SW --> TXH(["TX-H"])
    SW --> TXV(["TX-V"])
    CPL -- coupled --> PAD["6 dB pad"] --> CAL(["CAL OUT"])
    PLL -- OUTB --> B2["balun"] --> LO(["LO OUT"])
```

### RX signal chain (per channel, H and V identical)

```mermaid
flowchart LR
    LOIN(["LO IN (f)"]) --> MOD["TRF370417<br/>IQ modulator"] --> LOA["PSA4-5043+<br/>LO amp"] --> SPL["GP2S1+<br/>splitter"]
    DAC(["RP DAC<br/>cos / sin 5 MHz"]) --> DRV["THS4521 ×2"] --> MOD
    IN(["RX-H / RX-V"]) --> F["band-pass<br/>0.44–2.5 GHz"] --> LNA["PSA4-5043+<br/>LNA"] --> DEM["ADL5380<br/>IQ demodulator"]
    SPL -- "f + 5 MHz" --> DEM
    DEM --> NET["90° network<br/>5 MHz"] --> AMP["AD8130"] --> LPF["low-pass<br/>15 MHz"] --> IF(["IF-H / IF-V<br/>→ RP IN1 / IN2"])
```

**Mechanical stack** (bottom to top): Red Pitaya, power board, TX board, dual RX board. Each board has the
Red Pitaya's E1/E2 2×13 headers as pass-through sockets on its underside, plus a 1×4 socket (J7) that carries
12 V up the stack. The power board sits 18.6 mm above the Red Pitaya (Samtec ESQ-113-34); the boards above it
are 8.5 mm apart (Samtec SSQ; the TX sockets have long tails that get trimmed to about 5 mm after soldering).
LO, CAL, DAC and IF signals go between the boards and the Red Pitaya on short SMA cables. `STACK_assembly/`
opens the whole stack in KiCad's 3D viewer (`python tools/gen_stack_assembly.py`; needs the Red Pitaya STEP
in `datasheets/`).

![Stack, side view](docs/img/stack_side.png)

**Power:** a single external 12 V supply (12 V / 3 A; the stack draws ≈ 1.8 A). The power board makes the Red
Pitaya's 5 V and passes 12 V up; TX and RX each make their own clean rails (synchronous buck → ultra-low-noise
LT3045 LDOs; RX also a −4.5 V rail for the IF amplifiers).

## Boards

### Dual RX board — `RX_board/` (rev 0.1)
- **LO generation:** LO IN (synth f) → **TRF370417** IQ modulator, baseband from the two Red Pitaya DACs
  through 2 × **THS4521** (single-ended → differential, 1.7 V common mode, DC coupled for carrier trim) →
  LO = f + 5 MHz → **PSA4-5043+** LO amp → 3 dB pad → **GP2S1+** splitter → two equal-length lines to the
  channel baluns. A DAC amplitude table per frequency step levels the LO over the band.
- **Two channels (H, V), identical copies:** RX in → HFCN-440+ / LFCN-2500+ → 1k cal tap → **PSA4-5043+** LNA →
  TCM1-63AX+ balun → **ADL5380** → passive 90° network at 5 MHz (976 Ω / 33 pF) → **AD8130** (gain 4) →
  3rd-order 15 MHz LC low-pass → IF-H / IF-V to the Red Pitaya IN1 / IN2.
- **Loopback (optional):** CAL IN → **PE42520** switch (CAL_EN, off by default) → GP2S1+ → both LNA inputs.
- **Layout:** LO section on the left, the IF chains at the top / bottom edges far from the 5 MHz DAC baseband;
  SMAs at least 12.5 mm apart (cable nut and wrench).
- **Power:** 12 V (J7 stack or J1 bench jack) → LMR33630B 5.65 V → 3 × LT3045 (LO, RX-H, RX-V, ≈ 0.3 A each);
  TPS60403 + TPS7A3301 for −4.5 V.
- 4-layer JLC04161H-7628 (both inner layers GND), 50 Ω GCPW (0.38 mm / 0.25 mm) with smooth arc bends and via
  fences, ≈ 680 vias incl. GND stitching. Placement, routing and finishing fully scripted (`tools/rebuild_rx_pcb.sh`).
- Manufacturing files in `RX_board/fab/` (Gerber zip, placement, assembly drawings, KiCad BOM).

![RX top](docs/img/rx_top.png)

### TX board — `TX_board/` (rev 0.1)
- **LMX2594** wideband PLL/VCO, referenced to a 50 MHz TCXO (Epson TG2520SMN, ±0.5 ppm) with the internal
  doubler → 100 MHz phase detector; TI EVM loop filter (~150 kHz loop bandwidth).
- 0.5–2.5 GHz: VCO 8–10 GHz with the channel divider (÷4…÷16) on both outputs (coherent TX and LO).
- **TX path:** OUTA → balun → π attenuator footprint → **PHA-1H+** (≈ +22 dBm) → LFCN-2500+ →
  **RDC-20-252-5WX+** 20 dB coupler → **PE42520** absorptive SPDT → TX-H (J3, default) / TX-V (J1) (the idle
  antenna stays terminated in 50 Ω). The PA supply is an LT3045 enabled by a Red Pitaya GPIO, **off by default**.
- **Loopback sample:** coupled port → 6 dB pad → CAL OUT (≈ −4.5 dBm, always on; terminate it if unused).
- **LO path:** OUTB → balun → π attenuator footprint → LO OUT → RX board.
- SPI from E2 with 33 Ω series damping; TX_POL from E1 pin 8.

![TX top](docs/img/tx_top.png)

### Power board — `POWER_board/` (rev 0.1, unchanged from the base project)
- 12 V in through a 5.5/2.1 jack (it sticks up through a notch in the TX board) or a small push-in terminal,
  then a 4 A resettable fuse, P-MOSFET reverse protection and a 15 V TVS. 12 V goes up the stack on J7.
- LMR33630B buck, 5.1 V / 3 A, under-voltage lockout at 9.4 V. Feeds the Red Pitaya on E2 pin 1 through a
  2.5 A resettable fuse and a TVS.
- Diamond-shaped cut-out over the Red Pitaya's heatsink (it's mounted at 45°). Parts on top only.
- Gerbers, placement file and Farnell BOM in `POWER_board/fab/`.

![Power board top](docs/img/power_top.png)

## Red Pitaya interface

| Header / connector | Pin | Use |
|---|---|---|
| E2 | 3 / 4 / 5 / 6 | SPI MOSI / MISO / SCK / CS → LMX2594 |
| E2 | 1 | +5 V (from the power board into the Red Pitaya) |
| E2 | 12, 22, 25, 26 | GND (pin 21 left open: GND on Gen 1, NC on Gen 2) |
| E1 | 5 (DIO1_P) | PA enable (TX board, default off) |
| E1 | 6 (DIO1_N) | LMX2594 CE (pulled up, default on) |
| E1 | 8 (DIO2_N) | TX_POL: TX-H (low, default) / TX-V (high) |
| E1 | 10 (DIO3_N) | CAL_EN: loopback on (high) / off (low, default) |
| E1 | 7 / 9 / 11 (DIO2_P / DIO3_P / DIO4_P) | User LEDs D3 / D4 / D5 on the RX board (high = on) |
| E1 | 25, 26 | GND |
| OUT1 / OUT2 (SMA) | | DAC cos / sin 5 MHz → RX DAC I / DAC Q (software uses −sin, see `HANDOFF_NEXT.md`) |
| IN1 / IN2 (SMA) | | ← RX IF-H / IF-V (LV range) |

## Repository layout

```
RX_board/            KiCad 10 project, dual RX (generated schematic, PCB, fab/)
TX_board/            KiCad 10 project, TX
POWER_board/         KiCad 10 project, power board (from the base project)
STACK_assembly/      KiCad project showing the whole stack in 3D
lib/                 project symbols (LBand_Radar.kicad_sym), footprints, 3D models
tools/               Python generators: symbols, footprints, schematics, PCB setup, placement, netlist import,
                     finishing, fab export
tools/route/         grid routers (A* on F.Cu/B.Cu), hand routes, apply, render
tools/archive/       base-project scripts that do not apply here
docs/                images, parts guide, datasheet list, 1:1 fit-check print
ARCHITECTURE.md      architecture decisions and how the radar works
DETAILED_DESIGN.md   parts, levels, power budget, review, schematic and layout notes
PROGRESS.md          short log of decisions and checks
HANDOFF_NEXT.md      state for the next work session, software notes
```

## Manufacturing

JLCPCB 4-layer 1.6 mm, stack-up **JLC04161H-7628** (the 50 Ω track widths depend on it), ENIG.
Parts: Mini-Circuits direct for the RF parts (GP2S1+, RDC-20-252-5WX+, PSA4-5043+, TCM1-63AX+, filters),
TI / Mouser for the TRF370417, THS4521, TPS7A3301 and LMR33630B, pSemi PE42520 via Mouser, Samtec sockets.
Farnell BOMs for TX and RX are still to do (the power board's is in `POWER_board/fab/`).

## Author

Primoz Smogavec — FERI, University of Maribor.
