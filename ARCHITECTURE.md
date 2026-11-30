# L-Band Full-Polarimetric SFCW Radar: Architecture

**Architecture settled 2026-11-30** (user approval). Next: detailed design (part choice and levels,
see "To check in detailed design"), then schematics. Base project:
`C:\radarji\1_RedPitaya_L_band_modular` (single-polarization SFCW radar, 3-board stack on a Red Pitaya).

## Goal

Full-polarimetric (HH, HV, VH, VV) stepped-frequency CW radar, 0.5–2.5 GHz, on a Red Pitaya
STEMlab 125-14 (2 fast ADCs, 2 fast DACs). Two TX polarizations (switched), two RX polarizations
received simultaneously.

## Decisions

| # | Topic | Decision |
|---|---|---|
| 1 | RX sampling with only 2 ADCs | **Low IF**, f_IF = 5 MHz. Each RX channel delivers one real IF signal (RX-H on IN1, RX-V on IN2); I/Q is formed digitally (2026-11-30) |
| 2 | TX polarization switch | **One PA, SPDT after the PA** (TX-H / TX-V); the switch must handle **+22 dBm** (2026-11-30) |
| 3 | Frequency range | **0.5–2.5 GHz**, same as the base project (2026-11-30) |
| 4 | LO to two RX channels | One LO, split to two **matched** RX channels (equal paths, equal level) (2026-11-30) |
| 5 | Measurement timing | **Switch TX-H/TX-V at every frequency step**: both TX states are measured before the synth retunes (2026-11-30) |
| 6 | Calibration | **Internal loopback** (TX coupler sample, always on, to the RX board; cal on/off switch at RX CAL IN, moved there 2026-11-30 for TX space; injected into both RX inputs) for drift and RX-H/RX-V balance, plus **external targets** (trihedral, dihedral 0°/45°) for full polarimetric calibration (2026-11-30) |
| 7 | Board split | Same stack as the base project: **new TX board** (synth + PA + SPDT + loopback tap; TX layout done 2026-11-30), **new dual-channel RX board** (IQ-modulator LO + 2 RX channels; RX layout done 2026-11-30) replaces the RX board, **power board reused** (2026-11-30) |
| 8 | Synth phase coherence | **One LMX2594 only. The LO is made from the synth output by an IQ (SSB) modulator driven by the two Red Pitaya DACs** at f_IF. Replaces the earlier two-synth concept; see findings below (2026-11-30) |
| 9 | IF chain | Per channel: LNA → **ADL5380** IQ demodulator → **passive 90° network at 5 MHz** combining I and Q into one image-rejected real IF → differential amp → Red Pitaya input (2026-11-30) |
| 10 | Antennas | Not part of this design yet (2026-11-30) |
| 11 | FPGA / software | Runs on the Red Pitaya; ARM vs. FPGA split decided later (2026-11-30) |

## Block diagram

```mermaid
flowchart LR
    subgraph TX["TX board"]
        REF["50 MHz TCXO"] --> SYN["LMX2594<br/>f = 0.5–2.5 GHz"]
        SYN -- OUTA --> PA["PA ~+22 dBm"] --> CPL["coupler<br/>~-30 dB"] --> SW["SPDT<br/>≥ +22 dBm"]
        CPL -- TX sample --> CALSW["cal on/off<br/>switch + atten"]
    end
    SW --> TXH(["TX-H"])
    SW --> TXV(["TX-V"])
    subgraph RX["Dual RX board"]
        IQM["IQ modulator<br/>LO = f + 5 MHz"] --> LOA["LO amp"] --> LOS["2-way split"]
        CALSPL["2-way split"]
        RXH(["RX-H"]) --> CH["inj. coupler"] --> LNAH["filter + LNA"] --> DH["ADL5380"] --> PH["90° IF network"] --> AH["IF amp"]
        RXV(["RX-V"]) --> CV["inj. coupler"] --> LNAV["filter + LNA"] --> DV["ADL5380"] --> PV["90° IF network"] --> AV["IF amp"]
        LOS --> DH
        LOS --> DV
        CALSPL --> CH
        CALSPL --> CV
    end
    SYN -- "OUTB (LO OUT, f)" --> IQM
    CALSW -- "CAL OUT" --> CALSPL
    DAC1(["RP OUT1: cos 5 MHz"]) --> IQM
    DAC2(["RP OUT2: sin 5 MHz"]) --> IQM
    AH --> ADC1(["RP IN1"])
    AV --> ADC2(["RP IN2"])
```

## How it works

- **Phase coherence.** TX (OUTA) and the LO (OUTB through the IQ modulator) come from the same VCO.
  The IF phase is φ_TX − φ_LO = −φ_DAC, and the DAC phase comes from the same FPGA clock that samples
  the ADCs. The random phase of the synth after each relock cancels exactly at every step: no SYNC
  mode, no second synth, no clock locking. Synth phase noise stays correlated between TX and LO.
- **H/V coherence.** Both RX channels share one LO, and TX-H and TX-V are measured inside one step,
  so HH, HV, VH, VV share all phase terms except the path differences, which calibration removes.
- **f_IF = 5 MHz = 125 MHz / 25.** Exactly 25 samples per IF cycle; the DAC cos/sin tables and the
  digital downconversion are exact 25-point tables. Far from DC and 1/f noise. Dwell example:
  10 µs per TX state = 50 IF cycles, ≈ 100 kHz resolution bandwidth.
- **Image rejection.** A real mixer also takes noise from the image band (f + 10 MHz), ≈ 3 dB SNR
  loss. The ADL5380 I/Q outputs combined in a passive 90° network at the fixed 5 MHz IF reject it by
  ≈ 25–30 dB (Hartley receiver), so that loss is recovered with one ADC input per channel.
- **SSB modulator errors.** The carrier leak (LO at f) mixes the RX signal to DC and is removed by
  the AC-coupled IF chain. The unwanted sideband (f − 5 MHz) also lands on the IF, at ≈ −35…−45 dBc
  raw (≈ 1 % error). Both are trimmed per frequency with DAC gain, phase and DC offset, measured
  through the loopback path. This needs DC-coupled I/Q drive.
- **Loopback.** A ~−30 dB coupler after the PA (before the SPDT) feeds an attenuator and an on/off
  switch (GPIO), then CAL OUT on coax to the RX board, a 2-way split, and injection couplers before
  each LNA (low loss, so the noise figure is hardly affected). With the switch on, the radar measures
  itself: RX-H/RX-V gain and phase balance, drift with temperature, SSB trim. With the switch off,
  the cal-path isolation must keep the leak below the measurement floor. The TX-H/TX-V switch arms
  are not in the loop; external targets calibrate them.
- **Synth setup.** One LMX2594 as in the base project (doubler on, 100 MHz PFD, TI EVM loop filter,
  full-assist calibration). No SYNC mode is needed.

## Control and interfaces

- Red Pitaya DACs OUT1/OUT2 → RX board (I/Q drive, short coax). ADC IN1/IN2 ← RX board.
- SPI to one LMX2594 (as base project), CE.
- GPIO: PA_EN, TX_POL (SPDT select), CAL_EN (loopback switch).
- RF between boards: LO OUT (f) and CAL OUT, TX board → RX board.

## To check in detailed design (does not change the architecture)

Worked out in `DETAILED_DESIGN.md`. Done (2026-11-30): DAC interface and IQ modulator, LO amp and
splitter, TX SPDT, couplers and cal switch, IF chain (90° network, IF amp, filter, gain), power budget.

- Red Pitaya DAC output range, coupling and impedance vs. the IQ-modulator baseband input
  (common-mode bias; DC coupling needed for carrier trim); anti-image LPF after the DACs (125 MS/s,
  images at 120/130 MHz).
- IQ modulator choice (LTC5588-1, ADL5375, …): band 0.5–2.5 GHz, sideband and carrier suppression,
  output level → LO amp gain so each ADL5380 gets its nominal LO drive after the split.
- SPDT: P0.1dB well above +22 dBm, isolation target ≥ 35–40 dB over 0.5–2.5 GHz.
- Broadband couplers (5:1 band) for the TX tap and the RX injection; cal switch isolation.
- 90° IF network topology and tolerance (image rejection vs. component tolerance).
- IF amp gain and Red Pitaya input range (LV/HV jumper, 1 MΩ input).

## Findings: phase coherence of two LMX2594s (2026-11-30)

Kept as the reason for decision 8.

- A shared 50 MHz reference locks the synth *frequencies*, not their *phases*. After each step a
  fractional-N PLL relocks with an arbitrary phase (sigma-delta state, channel divider start state),
  so with two synths φ_TX − φ_LO is random per step. Splitting one LO to both RX channels keeps
  HH/HV and VH/VV coherent, but the SFCW range profile (IFFT over the steps) is destroyed.
- LMX2594 SYNC mode (datasheet SNAS696C, 7.3.10–7.3.12) could fix it, but our case (CHDIV 4…16,
  fractional N) is Category 3: SYNC pin required with critical timing to the OSCin edge (setup
  2.5 ns, hold 2 ns), doubler off (else Category 4 = no sync), new loop filter at 50 MHz PFD,
  ≈ 30–50 µs extra per step, forced VCO core/capcode (else ~10 ps jumps = 9° at 2.5 GHz), and the
  Red Pitaya clock locked to the reference. Too many risks for the absolute phase.
- Two synths plus a reference measurement per step (TX sample switched into one RX input) works but
  costs ≈ 50 % more sweep time and an RF switch in the RX path.

## Reused from the base project

- Stack mechanics: 95 × 60 mm outline, E1/E2 coordinates, Samtec ESQ/SSQ sockets, 12 V on J7.
- Power board (12 V in, Red Pitaya 5 V).
- LMX2594 + 50 MHz TCXO reference design and loop filter (TI EVM values).
- ADL5380 circuit and IF amp (AD8129/8130 class) from the base RX board, doubled.
- Power scheme on TX/RX: LMR33630B buck → LT3045 LDOs.
- 50 Ω GCPW on JLC04161H-7628.
