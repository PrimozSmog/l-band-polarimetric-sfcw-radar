# Detailed Design Notes

Part choice and signal levels, worked through the "To check in detailed design" list of
`ARCHITECTURE.md`. Datasheets downloaded for this project are in `datasheets/`; older ones are in the
base project (`C:\radarji\1_RedPitaya_L_band_modular\datasheets\`).

## 1. LO generation: IQ modulator and Red Pitaya DAC interface (2026-11-30)

### IQ modulator: TI TRF370417 (proposed)

Datasheet SLWS213A (`datasheets/trf370417.pdf`). Chosen because:
- 50 MHz–6 GHz, so 0.5 GHz is well inside the band (no low-end penalty).
- LO input and RF output are both **single-ended 50 Ω** (LON terminated with 50 Ω, RF_OUT
  AC-coupled): no baluns around the modulator.
- Datasheet (6.6, f_BB = 4.5/5.5 MHz, unadjusted, LO 8 dBm):

| f_LO | Sideband suppression | Carrier feedthrough | P1dB out |
|---|---|---|---|
| 400 MHz | −40 dBc | −38 dBm | 11 dBm |
| 945.6 MHz | −42 dBc | −40 dBm | 11 dBm |
| 1800 MHz | −50 dBc | −40 dBm | 12 dBm |
| 2500 MHz | −47 dBc | −37 dBm | 13 dBm |

- LO input −5…+12 dBm, nominal +4 dBm (7.4.2). The base-project LO OUT (LMX OUTB, up to ≈ +10 dBm,
  π pad on the TX board) covers this.
- Baseband inputs: differential I and Q, **common mode 1.7 V**, 5 kΩ ∥ 3 pF per pin, 1 GHz bandwidth.
  Nominal drive in the spec tables: 98 mVrms per pin.
- Supply 5 V, **205 mA typ / 245 mA max** (≈ 1 W): the largest load on the RX board, see power note.
- VQFN-24, 4 × 4 mm.
- LTC5588-1 and ADL5375 were the other candidates; analog.com was not reachable to check them. The
  TRF370417 meets all needs, so I did not look further.

Expected SSB output: about −6 dBm at the nominal drive (estimate from the −2 dB voltage gain, I and Q
adding in one sideband); the gain definition in the datasheet is ambiguous, so −6…0 dBm. P1dB is
11–13 dBm. The DAC amplitude is set per frequency step (levelling table, see section 5).

**Errors that land on the IF.** Only LO components at f ± 5 MHz move the RX signal (at f) to 5 MHz:
- The wanted LO at f + 5 MHz.
- The unwanted sideband at f − 5 MHz (−40…−50 dBc raw). For this LO component the RX signal is on
  the *other* side of the LO, so the Hartley 90° IF network rejects it by another ≈ 25–30 dB. Total
  ≈ −65…−75 dB before any DAC trim: the sideband error is negligible. DAC trim (gain/phase) is still
  possible but probably not needed.
- Carrier leak (LO at f): mixes the RX signal to DC; removed by the AC-coupled IF chain. DC offset
  trim from the DACs is still possible (DC coupled).
- DAC harmonics, DAC images (120/130 MHz) and modulator intermodulation create LO spurs at
  f ± 10, 15, … MHz and f ± 120 MHz. They put the RX signal at 10, 15, …, 120 MHz IF: removed by the
  IF filter and the digital downconversion. No sharp anti-image filter needed.

### Red Pitaya DAC → TRF370417 baseband

Red Pitaya STEMlab 125-14 (original) fast outputs (readthedocs, ORIG_GEN 125-14 spec + measurements):
- AD9767, 14 bit, 125 MS/s, ±1 V **into 50 Ω**, ≈ 50 Ω source, **DC coupled**, −3 dB at ≈ 50 MHz,
  harmonics ≈ −49 dBc at 10 MHz, SMA. The outputs are meant to be terminated in 50 Ω.
- Gen 2 boards: same DAC, ±1 V into 50 Ω or ±2 V into Hi-Z. The 50 Ω termination works for both.

Circuit per channel (I and Q identical):

```
RP OUT1 ──coax── SMA ──┬── 49.9 Ω to GND (termination)
                       └── RG ── THS4522 (FDA, ½) ── RC LPF ── BBIP / BBIN   (VOCM = 1.7 V)
                                 other input via RG to GND
```

- **Fully differential amp, TI THS4522** (dual THS4521, `datasheets/ths4521.pdf`): one package for
  I and Q (matched), 145 MHz bandwidth, rail-to-rail output, 5 V supply, 1.1 mA per channel, VOCM pin
  sets the output common mode to 1.7 V. It converts single-ended to differential and shifts the level
  in one DC-coupled stage.
- VOCM = 1.7 V from a divider on the 5 V rail with a buffer cap (or a small reference), shared by I
  and Q.
- Levels: DAC at ≈ 0.5 V peak (half scale, leaves room for offset trim and keeps DAC distortion low).
  FDA gain ≈ 0.6 V/V gives ≈ 0.3 V peak differential = 0.15 V peak ≈ 100 mVrms per pin = the
  datasheet nominal drive
  (corrected 2026-11-30; earlier text said 3 dB above). Final gain set with the TRF output measurement.
- RG ≈ 1 kΩ, so the FDA input does not load the 50 Ω termination.
- RC low-pass at the FDA output, ≈ 20 MHz corner (e.g. 49.9 Ω + 150 pF differential): kills DAC
  images and FDA noise; flat at 5 MHz (phase shift is identical for I and Q and calibrated anyway).
- Offset trim resolution: 2 V / 2¹⁴ × 0.6 ≈ 75 µV at the TRF input; fine enough for carrier nulling.
- The phase between I and Q is set in the FPGA tables (cos/sin, 25 points), so quadrature error of
  the analog path can be trimmed in software.

### LO chain after the modulator

ADL5380 LO input (datasheet, base project): −6…+6 dBm, nominal 0 dBm, differential (balun). It has an
internal limiting amplifier, so the exact level is not critical.

| Point | Level |
|---|---|
| TRF370417 RF_OUT | ≈ −6 dBm (set per step by the DAC amplitude) |
| LO amp gain | ≈ +10…12 dB (broadband gain block, 0.5–2.5 GHz, P1dB ≥ +18 dBm) |
| After amp | ≈ +8 dBm |
| 2-way splitter | −3.5 dB |
| Trace + balun loss | ≈ −1.5 dB |
| Each ADL5380 LO | ≈ +3 dBm (inside −6…+6 dBm, room for slope over frequency) |

A π pad after the amp sets the final level. The splitter and both LO paths to the ADL5380s are
laid out symmetric (decision 4).

**Parts (2026-11-30):**
- **LO amp: PSA4-5043+**, the LNA already used on the base RX board (0.05–4 GHz, ≈ 18 dB gain at
  1 GHz, P1dB ≈ +20 dBm at 5 V, 58 mA typ / 66 mA max). More gain than needed, so: TRF370417 at nominal drive
  (≈ −6 dBm) → PSA4-5043+ (≈ +12 dBm) → π pad ≈ 6 dB → splitter → balun → ≈ 0…+1 dBm per ADL5380.
  One part type for LNA and LO amp.
- **LO splitter: Mini-Circuits GP2S1+** (`datasheets/GP2S1+.pdf`): MMIC 2-way 0°, 500–2500 MHz
  exactly our band, 3 × 3 mm, insertion loss 0.9 dB typ above 3 dB, isolation 20 dB typ (9 min),
  amplitude unbalance 0.02 dB typ, phase unbalance 0.9° typ (5° max), 1.5 W.
  (SYPS-2-252+ was the alternative: 5–2500 MHz, but 1.3–1.8 dB excess loss at 2–2.5 GHz.)
- Baluns to the ADL5380 LO inputs: TCM1-63AX+ as on the base RX board.

## 2. TX polarization switch and loopback (2026-11-30)

### TX SPDT: pSemi PE42520 (proposed)

Datasheet DOC-73010 (`datasheets/pe42520.pdf`):
- SPDT **absorptive**, 9 kHz–13 GHz, UltraCMOS (SOI).
- Power: **36 dBm CW** (RFC–RFx), 26 dBm into the terminated port. At +22 dBm: 14 dB margin, and even
  the terminated arm takes the full PA power. IIP3 66 dBm.
- Insertion loss ≈ 0.8–1.0 dB up to 3 GHz. Isolation ≈ 45 dB at 3 GHz, higher below.
- 2.3–5.5 V supply, 120 µA; CTRL high ≥ 1.17 V, so a 3.3 V Red Pitaya GPIO drives it directly.
  16-pin QFN 3 × 3 mm.
- Absorptive matters: the antenna port that is off stays terminated in 50 Ω, so the off antenna
  always sees the same load (cleaner polarimetric calibration).
- 45 dB isolation is far better than any antenna cross-pol (typ. 20–30 dB), so the switch does not
  limit the polarimetric floor.

**Switching rate limit.** With the internal negative-voltage generator (pin 13 = GND) the PE42520
switches at most at **25 kHz**, settling 5.5 µs typ / 9.5 µs max. Measurement order to stay inside
this without an external −3.4 V supply: alternate the order every step (step k: H then V, step k+1:
V then H, …). Then the switch changes once per step, mid-step, and never at the step boundary.
With a step period ≥ 40 µs (synth calibration 25–40 µs + two dwells) the rate stays below 25 kHz.
Cost: ≈ 10 µs settle per step. FPGA/software must follow this order (note for decision 11).

### Loopback path

```
PA → LFCN-2500+ → RDC-20-252-5WX+ (20 dB) → PE42520 TX SPDT → TX-H / TX-V
                        │ coupled port
                        └→ PE42520 (cal on/off, other arm terminated) → π pad ≈ 10 dB → CAL OUT
CAL IN (RX board) → GP2S1+ → R_inj ≈ 1 kΩ → RX-H line before LNA
                           → R_inj ≈ 1 kΩ → RX-V line before LNA
```

- **TX coupler: Mini-Circuits RDC-20-252-5WX+** (`datasheets/RDC-20-252-5WX+.pdf`): 30–2500 MHz,
  20.5 dB ± 1.2…2.0 dB, 5 W, directivity 16 dB typ (14 min) at 2–2.5 GHz. Mainline loss 0.4 /
  0.6 / 1.1 dB typ (0.8 / 1.1 / 1.6 max) in 30–1000 / 1000–2000 / 2000–2500 MHz: costs ≈ 1 dB TX
  power at the top of the band. The coupler is after the PA so the loopback includes PA drift.
  With 16 dB directivity and an antenna return loss of ≈ 10 dB, the reflected wave adds ≈ −26 dB
  to the cal signal (≈ ±0.4 dB / ±3°). It is stable (fixed antennas), so fine for drift tracking.
- **Cal switch: a second PE42520.** Same part as the TX switch (one less part type). Absorptive:
  the cal line stays terminated when off, so the RX input match is the same with cal on or off.
- **RX injection: resistive tap.** A series resistor R_inj from the cal line onto the RX line
  before the LNA. With R_inj = 1 kΩ: coupling ≈ −27 dB, extra loss and NF ≈ 0.2 dB. No broadband
  directional coupler needed on the RX side (directivity does not matter for injection). The
  resistor's parasitic capacitance raises the coupling a few dB at 2.5 GHz; it is stable and
  calibrated. Same layout for both channels.
- **Cal splitter: GP2S1+** (same as the LO splitter).

**Levels:**

| Point | Level |
|---|---|
| PA output (after LFCN-2500+) | ≈ +22 dBm |
| Coupled port | ≈ +1.5 dBm |
| Cal switch on (−1 dB), π pad ≈ 10 dB, coax | ≈ −10 dBm at CAL OUT |
| GP2S1+ (−4 dB) | ≈ −14 dBm |
| R_inj tap (−27 dB) | **≈ −41 dBm at each LNA input** |

−41 dBm is a strong, clean signal but far below LNA compression; the pad value is set during
bring-up.

**Leakage with cal off:** −41 dBm − 45 dB (switch isolation) ≈ −86 dBm at each LNA input. It is a
fixed zero-range signal, far below the direct TX→RX antenna coupling, and removed with it in the
background calibration. No extra isolation needed.

**RX-H ↔ RX-V crosstalk through the cal network:** −27 dB (tap) − 20 dB (GP2S1+ isolation, 9 dB
min) − 27 dB (tap) ≈ −74 dB typ (−63 dB worst). Far below antenna cross-pol. A resistive splitter
would give only ≈ −60 dB: another reason for the GP2S1+.

## 3. IF chain: 90° network, IF amp, filter, levels (2026-11-30)

Per RX channel (H and V identical, laid out mirror-symmetric):

```
ADL5380 I+ ─ 100 nF ─ R ─┐                          ┌─ AD8130 ─ 200 Ω ─ LC low-pass ─┬─ SMA → RP IN
ADL5380 Q+ ──────── C ───┴─ node P ─ Rb to GND ─────┤   (diff → SE)    (3rd order,   200 Ω
ADL5380 I− ─ 100 nF ─ R ─┐                          │                   15 MHz)       │
ADL5380 Q− ──────── C ───┴─ node N ─ Rb to GND ─────┘                                GND
(Q+/Q− swap option: 4 × 0 Ω, two fitted)
```

### 90° network: one R and one C per polarity

- Each summing node is fed from I through R and from Q through C. The node voltage is
  V = (I·G + Q·jωC) / (G + jωC + Y_load). At ω = 1/(RC) the I and Q weights are equal and 90° apart,
  so the node carries (I ± jQ): the wanted sideband adds, the image-band noise cancels. Anything that
  loads the node to ground (Rb, AD8130 input capacitance) scales both weights the same way, so it does
  not upset the balance.
- Values: R_total = 1 kΩ (975 Ω + the ADL5380's 25 Ω per pin), C = 1/(2π · 5 MHz · 1 kΩ) = 31.8 pF
  (33 pF C0G or 27 + 4.7 pF). The 25 Ω source in series with C gives ≈ 1.4° error; can be trimmed with C.
- **Precision is not critical.** The image band carries only noise (no signal), and 20 dB rejection
  already recovers 2.96 of the 3 dB. With 1 % R and 2 % C0G, rejection is ≈ 30–35 dB before ADL5380
  quadrature error (≈ 0.2° typ). The extra suppression of the modulator's unwanted sideband
  (section 1) is a bonus.
- Which sign (I + jQ or I − jQ) keeps RF below the LO depends on the ADL5380 I/Q phase convention:
  4 × 0 Ω footprints swap Q+/Q−; fit one pair. Check on the bench with the loopback.
- 100 nF in the R branch blocks the ADL5380 DC (output common mode ≈ 2.5 V, plus the DC from
  carrier leak / self-mixing); the C branch already blocks DC. Rb to GND gives the node its DC level
  (0 V) and sets the level (below).
- The ADL5380 outputs see ≈ 1 kΩ differential: inside its "≥ 500 Ω = full linearity" range.

### IF amp: AD8130 (as base project), ±5 V

- High-impedance differential input: ideal for the two summing nodes. Differential to single-ended,
  gain 1 + RF/RG (min 1). ±5 V supply as on the base RX board.

### IF low-pass

- 3rd-order LC Butterworth, f_c ≈ 15 MHz, doubly terminated at 200 Ω (200 Ω series from the AD8130,
  200 Ω shunt at the output; AD8130 peak current ≈ 10 mA at full scale). Its output is a 100 Ω source
  into the Red Pitaya 1 MΩ input; keep the coax short (30 cm ≈ 30 pF, include it in the last C).
- **Why it is needed: aliasing onto 5 MHz.** The DAC images (120 and 130 MHz) put LO spurs at
  f ± 120 / 130 MHz. They move the RX signal to 120 / 130 MHz IF, and the ADC (125 MS/s) folds both
  onto 5 MHz. 130 MHz folds with the same sign (only a gain change, calibrated away); 120 MHz folds
  conjugated (an image-type error that calibration cannot remove). Budget: DAC sinc ≈ −28 dB, Red
  Pitaya output roll-off ≈ −10 dB, DAC-side RC ≈ −16 dB → spur ≈ −54 dBc; IF low-pass at 120 MHz
  ≈ −54 dB, Red Pitaya input roll-off ≈ −10 dB → error ≈ −118 dB. Without the IF low-pass ≈ −64 dB;
  still OK, so the low-pass is a safe margin, not a hairline.
- Other spurs (10, 15 MHz … IF from DAC harmonics, modulator IM) are rejected by the digital
  downconversion: with a dwell of an integer number of 5 MHz cycles (e.g. 10 µs = 50 cycles), all
  multiples of 100 kHz are exact nulls.

### Levels and gain

- ADL5380: voltage conversion gain ≈ 6.9 dB (450 Ω load), IP1dB ≈ 11.6 dBm, max linear output
  2 Vpp differential (datasheet Table 1 / applications).
- Wanted sideband: the node carries √2 × the I amplitude (I and Q add coherently, ÷ |1 + j|).
- Red Pitaya LV range: ±1 V (2 Vpp), 1 MΩ. ADC noise ≈ 0.5 mV rms in 62.5 MHz ≈ 63 nV/√Hz.
- Front-end noise at the ADL5380 output is only ≈ 10 nV/√Hz (0.45 nV/√Hz × NF ≈ 1.5 dB × voltage
  gain ≈ 18: LNA 18 dB + ADL5380 6.9 dB). With unity IF gain the **Red Pitaya ADC noise dominates by
  ≈ 16 dB**; IF gain buys sensitivity but costs headroom.
- The trade-off is set by the strongest signal, the direct TX → RX antenna coupling, which depends on
  the antennas (not designed yet). Example: 40 dB antenna isolation → ≈ −20 dBm at the LNA input →
  ≈ +5 dBm at the ADL5380 input: the IF gain must then stay near 1, and the ADC sets the noise floor.
- **Proposal:** gain set by resistors (Rb divider and AD8130 RF/RG), range ≈ 0.5…10 (−6…+20 dB),
  nominal ×2 overall, chosen at bring-up with the real antennas. Same footprints for H and V. A
  π-pad footprint between LNA and ADL5380 (0 Ω by default) for strong direct coupling.
- Dynamic range per 10 µs dwell at the ADC: 0.71 V rms full scale / (63 nV/√Hz × √100 kHz ≈ 20 µV)
  ≈ 91 dB; coherent averaging over more cycles adds 3 dB per doubling.

### Note: one RC pair covers the whole 0.5–2.5 GHz band (2026-11-30)

The 90° network works at the IF, and the IF is always 5 MHz whatever the RF step (the DACs set it),
so a fixed R and C are correct at every RF frequency. The RF-dependent 90° split happens inside the
ADL5380 (LO polyphase + limiters); its quadrature error vs. LO frequency is what sets the image
rejection across the band. Even 5° error (likely only near the 0.4 GHz band edge) still gives
≈ 27 dB, enough to recover the 3 dB. Check over the band at bring-up with the loopback.

## 4. Power budget (2026-11-30)

Base scheme kept: one external 12 V, power board → Red Pitaya 5 V, 12 V up the stack on J7; each RF
board makes its own rails (LMR33630B buck → LT3045 LDOs).

### Dual RX board

| Rail | Loads | Current |
|---|---|---|
| 5V_LO (LT3045 #1) | TRF370417 245 mA max, PSA4-5043+ (LO amp) 66 mA, THS4522 3 mA | ≈ 0.30 A |
| 5V_RXH (LT3045 #2) | ADL5380 245 mA, PSA4-5043+ (LNA) 66 mA, AD8130 +11 mA | ≈ 0.31 A |
| 5V_RXV (LT3045 #3) | same as RX-H | ≈ 0.31 A |
| −5 V (TPS60403 charge pump, as base) | 2 × AD8130 ≈ 22 mA → ≈ 50 mA input from 5V_RXH via ferrite + LC | ≈ 0.05 A |
| **Total at 5 V** | | **≈ 0.97 A** |

- Three LT3045 (0.5 A each) at ≤ 65 % load. One rail per channel keeps H and V identical and
  isolated from each other and from the LO section.
- Buck at **5.65 V** (as on the TX board) instead of the base RX's 6.24 V: LT3045 dropout ≈ 0.26 V
  at 0.5 A leaves enough headroom for its PSRR, and the LDO loss drops to 0.65 V × 0.97 A ≈ 0.63 W
  (≈ 0.2 W per LT3045).
- Board input ≈ 5.65 V × 0.97 A / 0.9 ≈ 6.1 W → **≈ 0.51 A at 12 V**. RX J7 PTC ≈ 1.1 A hold
  (base TX uses 0.5 A; too small here).
- ≈ 5.5 W dissipated on a 95 × 60 mm board, mostly in the TRF370417 and the two ADL5380s (≈ 1.2 W
  each): exposed pads with via arrays into the inner ground planes; check temperatures at bring-up.

### TX board

| Rail | Loads | Current |
|---|---|---|
| 3.3 V (LT3045s as base: VCO/DIG/RF/XO) | LMX2594 ≈ 340 mA (one output on; both on a bit more), 2 × PE42520 0.12 mA each | ≈ 0.4 A |
| 5 V PA (LT3045, EN = PA_EN) | PHA-1H+ 210 mA | 0.21 A |

- Same as the base TX board; the two PE42520 add almost nothing (they run from 3.3 V).
- Board input ≈ 5.65 V × 0.61 A / 0.9 ≈ 3.8 W → ≈ 0.32 A at 12 V. The base 0.5 A PTC still fits.

### Whole stack at 12 V

| Load | 12 V current |
|---|---|
| Red Pitaya (≤ 2 A at 5.1 V, worst case) | ≈ 0.95 A |
| TX board | ≈ 0.32 A |
| RX board | ≈ 0.51 A |
| **Total** | **≈ 1.8 A (≈ 22 W)** |

- Inside the power board's 4 A input fuse and its LMR33630B (3 A, Red Pitaya only). A 12 V / 3 A
  supply is enough.

## 5. Critical review of the whole design (2026-11-30)

Every block re-checked against the datasheets before schematics. Findings ranked by severity.

### Must fix (would have been a real hardware problem)

**R1. TX SPDT hot-switching limit.** PE42520 Table 2: RF input power, **hot switch, CW: 20 dBm**
(300 kHz–13 GHz). The switch sees ≈ +21…+21.6 dBm (PA +22 dBm minus 0.4–1.1 dB coupler loss), so
switching while the PA drives it is outside the rating. We switch at every step.
- Fix (no hardware): blank the TX for the switch event. Write LMX2594 OUTA_PD = 1 (R44[6]) by SPI,
  toggle TX_POL, wait for the switch to settle (≤ 9.5 µs), write OUTA_PD = 0. Two extra SPI writes per
  step (≈ 1 µs each). The PA has no drive while OUTA is off. The LO (OUTB) stays on.
- Any transient on the VCO from the output buffer is common to TX and LO and has settled before the
  next dwell (it falls inside the 10 µs switch settle anyway).
- Fallback: run the PA ≤ +19 dBm at the switch (π pad before the PA): no blanking, 3 dB less TX.

**R2. LO level slope over the band.** PSA4-5043+ gain: 22.1 dB at 0.5 GHz, 18.4 dB at 1 GHz,
13.3 dB at 2 GHz, ≈ 12 dB at 2.5 GHz (datasheet table): ≈ 10 dB slope. With a fixed DAC level the LO
at each ADL5380 would go from ≈ +5 dBm (0.5 GHz) to ≈ −5 dBm (2.5 GHz): the whole −6…+6 dBm window,
and the PSA4-5043+ only ≈ 3 dB below P1dB at 0.5 GHz.
- Fix (no hardware): **DAC amplitude levelling table per frequency step.** The TRF370417 output is
  proportional to the baseband amplitude, so the DAC sets the LO level: lower drive at the low end
  (TRF ≈ −12 dBm at 0.5 GHz), nominal at the top (≈ −3…−6 dBm at 2.5 GHz). Target ≈ 0 dBm at each
  ADL5380 at all frequencies, PSA4-5043+ ≥ 8 dB below P1dB. π pad after the amp ≈ 3 dB.
- The table is measured once at bring-up (spectrum analyser at an ADL5380 LO input) and kept fixed;
  the calibration then sees a constant LO.
- Lower drive only lowers the wanted output; sideband suppression in dBc stays the same; carrier
  feedthrough in dBc gets worse but lands at DC (harmless).

### Should change (recommended before schematics)

**R3. 5 MHz baseband and 5 MHz IF on the same RX board.** The DAC baseband (≈ 0.3 V at exactly 5 MHz)
and the IF chain (µV-level signals at exactly 5 MHz at the summing nodes) share the RX board. Any
coupling is a coherent error at exactly the IF: constant, so it is removed by the background
measurement (R5), but it must stay small and stable with temperature.
**Decision (user, 2026-11-30): LO generation stays on the RX board (decision 7 unchanged).** Handled by layout:
- LO section (DAC SMAs, THS4522, TRF370417, LO amp, LO splitter) in its own corner of the board, the
  two IF chains (summing nodes, AD8130, low-pass, IF SMAs) at the far end. DAC SMAs placed next to
  the THS4522, so the 5 MHz baseband never crosses the board.
- Baseband I/Q routed differential, tightly coupled, short, on an inner-layer-shielded path (GND
  above and below), never parallel to IF traces.
- Shield-can footprint over the LO section and over each IF chain (fit if needed).
- Summing nodes kept small (R, C and AD8130 inputs tight together), surrounded by GND pour + vias.
- Separate LDO rails already planned (5V_LO / 5V_RXH / 5V_RXV); THS4522 on 5V_LO only.
- Bring-up check: with PA off, the residual 5 MHz at the ADC must be stable and well below full
  scale (target < −80 dBFS); then it is subtracted.

**R4. Clean −5 V for the AD8130s.** The TPS60403 charge pump (base RX) switches at ≈ 250 kHz with
wide tolerance; its 20th harmonic lands near 5 MHz and is not coherent with the Red Pitaya clock, so
it cannot be calibrated out. Add a negative ultra-low-noise LDO (e.g. LT3093) after the charge pump,
plus the LC filter. Similarly the LMR33630B (≈ 1.4 MHz, 4th harmonic ≈ 5.6 MHz ± tolerance): keep the
LT3045s and ferrites, and check for spurs near 5 MHz at bring-up.

### Calibration / software items (no hardware change, but must be planned)

**R5. Coherent 5 MHz leakage.** The Red Pitaya DAC outputs carry 5 MHz at the IF frequency; any
coupling into IN1/IN2 (inside the Red Pitaya, between coax cables, on the boards) gives a constant
complex offset per step. Remove with a "dark" background measurement: PA off (PA_EN low), cal off,
same DAC table, store per step, subtract. Repeat when the DAC table changes.

**R6. Loopback measurement includes the antenna path.** The TX keeps radiating through the SPDT
while cal is on (the PE42520 has no all-off state; truth table: always RF1 or RF2 on). The direct
antenna coupling (likely −30…−20 dBm at the LNA) is stronger than the cal signal (−41 dBm). Use
cal-on minus cal-off (coherent subtraction, static scene). A higher cal level (smaller π pad) helps.

**R7. Measurement sequence per step (for the FPGA/ARM decision):** SPI retune → VCO calibration
(25–40 µs, full assist) → dwell A (10 µs) → OUTA_PD = 1 → TX_POL toggle → settle 10 µs → OUTA_PD = 0
→ dwell B (10 µs). Order alternates every step (H,V / V,H / …) so the switch changes once per step
(25 kHz limit of the PE42520). ≈ 70–80 µs per step, ≈ 16 ms for 201 steps, full matrix.

### Accepted limits (property of the design, not errors)

**R8. Sensitivity is limited by the Red Pitaya ADC noise** (≈ 63 nV/√Hz, ≈ 16 dB above the front-end
noise at unity IF gain) whenever the direct antenna coupling forces a low IF gain. Same in the base
project. Gain resistors leave it adjustable; final value with the real antennas.

**R9. IN1/IN2 crosstalk inside the Red Pitaya:** > 55 dB (original board, < 30 MHz), > 70 dB (Gen 2).
Sets a polarimetric channel-crosstalk floor of ≈ −55 dB on an original board: far below antenna
cross-pol, and removed by the polarimetric calibration (linear and constant). If a new Red Pitaya is
bought, take Gen 2.

### Key assumption to verify before ordering boards

**R10. OUTA and OUTB keep a fixed phase relation after every retune: confirmed from the datasheet
(2026-11-30).** Figure 24 (Channel Divider) and Figure 26 (Phase SYNC Diagram): the VCO feeds one
channel divider chain (1/2, SEG1 2 or 3, SEG2, SEG3) and one divider mux; the output of that mux is
split to both the RFoutA mux and the RFoutB mux. With OUTA_MUX = OUTB_MUX = channel divider, both
outputs carry the same divided signal, so a random divider start state after a retune shifts both
outputs equally. The only difference is the fixed path through the two output buffers.
- The datasheet has no explicit spec for A-to-B phase; this follows from the block diagrams.
- The VCO-core/capcode bimodal delay (~10 ps, 7.3.12) and the +2.5 ps/°C drift are upstream of the
  split or track on one die: common to TX and LO.
- Keep OUTA_PWR and OUTB_PWR fixed (or fixed per step in the table): the buffer delay may depend on the
  power setting; any such shift is deterministic and calibrated.
- Still worth a quick bench check on the first board (loopback over many retunes), but no longer a
  reason to delay the design.

**Good news found in the review: phase settling is relaxed.** After a retune the VCO phase transient
is common to TX and LO; only the residual *frequency* error times the target delay appears in the
measurement (Δφ = 2π · Δf · τ). For τ = 100 ns and 1° error, Δf < 28 kHz is enough.

### Checked and OK

- Frequency coverage 0.5–2.5 GHz: TRF370417 (0.05–6 GHz), ADL5380 (0.4–6 GHz), GP2S1+ (0.5–2.5 GHz),
  RDC-20-252-5WX+ (0.03–2.5 GHz), PSA4-5043+ (0.05–4 GHz), PE42520 (9 kHz–13 GHz), LMX2594 CHDIV
  4…16, HFCN-440+ / LFCN-2500+ RX filters.
- Part status: TRF370417 and THS4522 ACTIVE (ti.com, 2026-11-30); PE42520 datasheet revised 07/2026.
- PE42520 CW power (36 dBm) and terminated-port power (26 dBm) at +22 dBm.
- DAC → THS4522 → TRF370417 levels and common mode (THS4521 input range includes the negative rail;
  noise gain 1.6, stable).
- RX-H ↔ RX-V isolation via the cal network (≥ 63 dB) and via the LO splitter (leaked RF lands at DC
  or 10 MHz, not at 5 MHz).
- Aliasing of DAC images (120/130 MHz) onto 5 MHz: ≈ −118 dB with the IF low-pass.
- Phase noise: one VCO for TX and LO (range correlation); Red Pitaya clock jitter at 5 MHz ≈ 0.6 mrad.
- Synth spurs: common to TX and LO; only spur × spur lands on the IF (≈ −120 dBc).
- TX harmonics (2f, 3f pass the LFCN-2500+ at low f): they convert to 10/15 MHz IF with the LO
  harmonics, rejected digitally.
- Power: stack ≈ 1.8 A at 12 V (PSA4-5043+ current corrected to 66 mA max, +30 mA).
- Bench safety: never connect TX to an RX input without ≥ 30 dB attenuation.

### Second pass (2026-11-30): design valid

New checks, all OK:
- **THS4522 ranges (datasheet, 5 V):** VOCM range 1–4 V guaranteed (1.7 V inside), input common mode
  −0.1…3.6 V, output 0.15–4.75 V, VOCM input 46 kΩ (drive from a stiff divider + cap).
- **Reciprocal mixing with the LO's additive noise** (DAC, THS4522 ≈ 7 nV/√Hz, TRF370417 floor
  −161 dBm/Hz): LO noise ≈ −144…−156 dBc/Hz (worst at 0.5 GHz with the levelling table lowering the
  drive), −3 dB after the ADL5380 limiter. With strong direct coupling (−20 dBm at the LNA) this gives
  ≈ −167 dBm/Hz input-referred: below the ADC-limited floor (≈ −157 dBm/Hz) that applies in that same
  case. With weak coupling it is negligible. Not a limit.
- **Limiter in the ADL5380 LO path:** carrier leak and unwanted sideband produce LO components at
  f, f − 5, f + 10, f + 15 MHz; only f − 5 lands on the IF (already counted, Hartley-rejected).
- **TX power leaking into the LO path or the LO coax:** a component at f in the LO port mixes the RX
  signal to DC; leaking out through the ADL5380 LO→RF path it is a constant zero-range signal.
- **LFCN-2500+:** insertion loss ≤ 1.0 dB up to 2500 MHz (datasheet), so the top band edge is fine.
- **IF network loading:** every ADL5380 output sees ≥ ≈ 1 kΩ at 5 MHz and ≥ Rb at high frequency;
  AD8130 bias current × Rb gives only mV offset.
- **Alternating H/V order (R7):** even and odd steps see different settle histories (after retune vs.
  after TX blanking, PA thermal tail). The errors are multiplicative and repeat exactly, so the
  per-frequency calibration removes them, **provided the sequence and timing are identical in
  calibration and measurement**. Rule for the software: one fixed sequence, never changed between a
  calibration and the measurements that use it.

## 6. Changes made while drawing the schematics (2026-11-30)

- **DAC drivers: 2 x THS4521 (VSSOP-8) instead of 1 x THS4522.** Each I/Q driver draws cleanly with its
  own feedback and its own VOCM divider (1.87k / 1k + 1 uF, 1.69 V). I/Q gain/phase mismatch of the
  analog path is trimmed by the DAC tables anyway.
- **Negative rail: TPS60403 -> TPS7A3301 (-4.47 V, 28.0k / 10.0k)** instead of LT3093 (analog.com not
  reachable for the datasheet; the TI part is equivalent and documented). AD8130 runs on +5 V / -4.5 V.
- **No Q+/Q- swap jumpers in the 90 deg network.** If the network picks the wrong sideband, the LO is put
  at f - 5 MHz instead of f + 5 MHz (DAC sin sign). Pure software.
- **Cal injection taps are terminated:** CAL_H / CAL_V lines end in 49.9R right at the LNA input, the
  1k tap sits beside it. Coupling is then about -32 dB (not -27 dB). The TX cal pad is 6 dB
  (37.4 / 150 / 150R) so the LNA still sees about -41 dBm with cal on.
- **TX_POL = Red Pitaya E1 pin 8 (DIO2_N), CAL_EN = E1 pin 10 (DIO3_N)**, 1k series + 100k pull-down each
  (defaults: TX-H, cal off). Both on the right column of E1, next to the PA_EN / LMX CE lines.
- PE42520 LS = GND, VSS_EXT = GND (internal negative generator, 25 kHz switching limit, see R7).
  Cal switch (now on RX, section 7/8): RF2 = 49.9R (cal off, CAL_EN low), RF1 = splitter (CAL_EN high).
  **Correction 2026-11-30 (recheck):** PE42520 Table 4 with LS = 0: CTRL low -> RFC-RF2, CTRL high -> RFC-RF1
  (the first schematics assumed the opposite). RX: RF1/RF2 nets swapped at U11 so CAL_EN low = cal off. TX: J3
  (RF2, TX_POL low = default) relabelled TX-H, J1 (RF1) TX-V; copper unchanged.
- AD8130 gain set to 4 (3k / 1k) as a start; Rb = 1k at each summing node. Both to be set at bring-up.
- RX board 5 V indicator LED on +5V_LO; ferrite values hidden on the sheet (BLM18PG221SN1).
- Stack sockets keep the same refs on all boards: J7 = 12 V, J8 = E1, J9 = E2 (RX generator reserves them).
  Header use across the stack (checked from the netlists): power board E2-1 (+5 V in) and GND; TX E2-3..6
  (SPI), E1-5 (PA_EN), E1-6 (LMX CE), E1-8 (TX_POL), E1-10 (CAL_EN); RX only GND. No conflicts.
- Power board unchanged: it only feeds the Red Pitaya and passes 12 V up J7 (TX ~0.32 A + RX ~0.51 A
  at 12 V, inside its 4 A input fuse).
- Software note: LMX OUTB_PWR now drives the TRF370417 LO input (nominal +4 dBm, range -5...+12 dBm)
  instead of an ADL5380 (0 dBm). ADL5380 ENBL to GND = enabled (datasheet: grounded or open = on).
- Custom footprints drawn (`tools/gen_footprints_pol.py`, 2026-11-30): Mini-Circuits_DQ1225 (GP2S1+, PL-282)
  and Mini-Circuits_TT2315 (RDC-20-252-5WX+, PL-710). TRF370417 uses QFN-24 4x4 EP 2.5 mm (datasheet EP 2.45 mm; check at layout).

Schematic status: TX (`TX_board/`, A3, base sheet + new block) and RX (`RX_board/`, A2, 221 parts, generated
by `tools/gen_rxp_schematic.py`). Both ERC-clean (0 messages); the RX netlist
is checked against the intent with `python tools/gen_rxp_schematic.py --check`. PDFs in each board folder.

## 7. TX board layout (2026-11-30)

- **Cal on/off switch moved from the TX board to the RX board** (PE42520 at RX CAL IN, CAL_EN from E1 pin 10
  on the RX board's pass-through header, 1k + 100k pull-down, VDD from +5V_LO). Reason: no room for a second
  switch in the TX RF corner without crossing RF lines. TX: coupler CPL -> 6 dB pad -> CAL OUT, always on
  (~ -4.5 dBm). Levels at the LNAs unchanged (~ -41 dBm with cal on, 45 dB isolation off).
- Base TX layout kept (LMX2594, loop filter, power, headers). Reworked: bottom-left corner + PA LDO cluster.
- SMAs all on the left edge: J2 LO OUT y 110, J4 CAL OUT y 126.5, J3 TX-H y 137, J1 TX-V y 152 (labels swapped
  in the recheck, see section 6)
  (the E1 header J8 occupies the whole bottom edge x 116-147).
- RF chain goes down in one column (x 112.54): PA (U2) -> C49 -> FL1 (LFCN-2500+) -> DC1 (coupler, mainline
  right column) -> U6 (PE42520, RFC on top). TX-H: U6 RF2 -> F.Cu corridor beside the coupler -> J3.
  TX-V: U6 RF1 -> via -> B.Cu (GCPW over In2 GND) -> via -> J1. The two TX paths differ (2 vias on TX-V);
  covered by the external-target calibration.
- PA LDO cluster (U5 + parts, R28/R29, D3/R10) moved to x 146-160, y 136-150; +5V_PA routed to L5 (0.5 mm).
- Rebuild sequence (all scripts, PCB editor closed): copy base TX PCB -> `tools/tx_pcb_update.py` (netlist)
  -> `tools/route/export_geom_tx.py` -> `tools/route/route_tx_pol.py` (system python, ~5 min) ->
  `tools/route/apply_routes_tx.py` -> `tools/tx_pcb_finalize.py` (silk) -> `tools/tx_pcb_stubs.py` ->
  `tools/route/rf_fillet.py` (RF corners -> arcs; extra nets PA_OUT, LPF_IN, DC1-IN/OUT/CPL, J1/J3/J4-In, LO_RF).
- Result: DRC 0 errors, 0 unconnected, parity clean; only the 3 intended lib_footprint_mismatch on the
  stacking sockets (J7/J8/J9, from the base project). Render: `TX_board/tx_top.png`.

### Notes for later sections

- RX board power: see section 4 (≈ 0.97 A at 5 V, three LT3045 rails).
- **The base RX board baseband is zero-IF:** AD8130 with a 1 kΩ / 4.7 nF RC (τ 4.7 µs, ≈ 34 kHz).
  That would kill a 5 MHz IF. The IF chain must be redesigned (section 3), not copied.

## 8. RX board layout (2026-11-30)

### Floorplan (`tools/place_rxp.py`)

- **LO section, left:** DAC I (J2, y 112.5), LO IN (J4, y 125), DAC Q (J3, y 138) on the left edge. TRF370417
  at (117, 125.25) with the I driver (U7) right above and the Q driver (U8) right below: baseband pairs ~5 mm.
  LO amp -> 3 dB pad -> GP2S1+ (PS1) at y 125.58; from PS1 two straight, equal LO lines (11.5 mm) up / down
  to the baluns T1 / T2.
- **RX-H (ADL5380 at y 118) and RX-V (y 135.7) are translation copies:** RX SMA on the right edge -> filters ->
  cal tap -> LNA -> pad -> balun -> ADL5380 (LO enters from the left, RF from the right, I on top, Q below).
  The LNA bias chokes sit between the two RF lines. RX-V is 6.3 mm closer to RX-H than first planned so its RF
  line passes above the fixed 12 V stack socket J7 (pins at x 164, y 139-146.6).
- **IF chains far from the DAC baseband (R3):** RX-H network + AD8130 above its ADL5380, IF-H SMA (J10) on the
  top edge at x 167; RX-V network below, IF-V SMA (J12) on the bottom edge at x 161.4. Both >= 30 mm from
  the THS4521s. The Q (H) / I (V) outputs reach their network on B.Cu (under the In1 / In2 GND planes); the
  summing nodes stay on F.Cu, small.
- **Cal:** CAL IN (J5) on the top edge (x 180.5, top right corner) -> PE42520 -> GP2S1+ (PS2) -> taps above
  both RF lines (49.9R termination + 1k tap right at each LNA input); CAL_V crosses RX-H on B.Cu.
- **SMA spacing (user check, 2026-11-30):** at least 12.5 mm between neighbouring SMAs on every edge, so the cable
  nut (8 mm across flats, 9.2 mm across corners) and a wrench fit: left 12.5 / 13 mm, right (RX-H, RX-V)
  17.7 mm. CAL IN first sat between RX-H and RX-V at 8.85 mm pitch and moved to the top edge. The left-edge SMAs
  sit ≈ 10 mm above the TX board's SMAs (same as the base project): straight plugs fit, tighten the TX ones first.
- **Power:** buck bottom right; LDO RX-H top strip (under E2), LDO RX-V + fuse + diode beside J7, LDO LO bottom
  strip (above E1); -4.5 V (charge pump + TPS7A3301) left of RX-V, below the LO amp, >= 10 mm from U8.
  Bench jack J1 bottom left (opening on the left edge).
- Layers: F.Cu signal, In1 GND, **In2 GND** (no power plane: three 5 V rails, routed as tracks), B.Cu signal + GND.
  Net class POWER clearance 0.15 mm (0.65 mm pitch VSSOP pins next to +5V_LO); the short PE42520 nets are
  left in the Default class (QFN pin to exposed pad 0.2 mm).

### Schematic changes for the layout (`tools/gen_rxp_schematic.py`, ERC 0, `--check` OK)

- **LO splitter ports swapped:** PS1 pin 9 -> RX-H, pin 7 -> RX-V (the outputs are equivalent).
- **Balun outputs swapped at both ADL5380 LO inputs** (C44 -> LO_x_N, C45 -> LO_x_P, same for V): LO phase
  +180 deg, identical on H and V; calibration removes it.
- **Q driver outputs swapped at the TRF370417:** THS4521 (U8) VOUT- -> BBQN, VOUT+ -> BBQP. This inverts Q:
  the software flips the sign of the sin table (the same knob as the sideband choice in section 1).

### Routing (`tools/route/route_rxp.py`)

- Hand routes: RX-H / RX-V RF chains, LO chain (LO IN -> TRF370417 -> LO amp -> pad -> PS1) and the LO split,
  50 ohm GCPW 0.38 mm / 0.25 mm gap. At the 0.5 mm pitch QFN pins the links run 0.25 mm wide (0.6 mm straight
  out of the pin before any bend). The PS1 -> T1 / T2 LO lines are mirror images (equal length).
- ADL5380 ADJ pins: fixed hand path around the RF input cap (corner pin next to RFIN).
- GND: QFN / LDO GND pins tied to the exposed pad; vias in the exposed pads without thermal vias (TRF370417,
  LT3045, GP2S1+); fan-out via at every other GND pad; stitching vias along the RF tracks.
- Escape stubs (0.2 mm) on the signal pins of the 0.5 / 0.65 mm pitch QFNs; then a local pass ties every
  fine-pitch IC pin to its nearest same-net pad (decoupling, feedback) with 0.2 mm before anything else is
  routed; then A* joins the groups of every net (signals first, supplies last at 0.3-0.8 mm, narrow retry).
- Net classes: the short QFN-pin links (TRF LO in, ADL5380 RF / LO in, PE42520 nets) are in Default (0.15 mm),
  the longer RF lines in RF_50 (0.25 mm).

- **RF bends are tangent arcs** (`tools/route/rf_fillet.py`, radius up to 1.5 mm, smaller where the segments are
  short): every corner of the RF tracks on RX and TX (2026-11-30, recheck). Corners at a via or a T-junction (shunt
  pads) stay as they are.
- **RX-H summing node N** is hand-routed straight (≈ 4 mm instead of the router's 9.8 mm loop past the E2 / SPI pins).

- **User LEDs** (2026-11-30, user request): D3-D5 (yellow 0603) + 1k R77-R79 on Red Pitaya E1 pins 7 / 9 / 11
  (DIO2_P / DIO3_P / DIO4_P), high = on, ≈ 1.3 mA; placed in a row above E1, left of the RX-V IF amplifier. Same
  pins on the SISO radar's RX board.

### Recheck (2026-11-30)

- Pin functions of every new part checked against its datasheet: TRF370417, THS4521, PE42520, GP2S1+,
  RDC-20-252-5WX+, PSA4-5043+, TPS7A3301 (EN pin 13 tied to IN: allowed), ADL5380 (ENBL low = on, RADJ 1.5k to VS
  for < 3 GHz), AD8130 (PD high = on, REF = GND).
- **Found and fixed:** PE42520 truth table (LS = 0): CTRL low -> RF2, CTRL high -> RF1 (section 6 correction).
  RX cal switch nets swapped (CAL_EN low = RF2 = 50 ohm = cal off); TX J3 = TX-H (RF2, TX_POL low), J1 = TX-V.
- Measured RX lengths: RF path SMA -> ADL5380 H 29.03 mm, V 29.15 mm (0.12 mm, ≈ 0.7 deg at 2.5 GHz); LO path
  PS1 -> ADL5380 18.04 mm on both; TRF370417 baseband pairs equal. All residues are constant and calibrated.
- 90 deg network: 33 pF vs 31.8 pF ideal plus the ADL5380 25 ohm per pin -> 0.3 dB / 1.5 deg -> image rejection
  ≈ 33 dB (enough: 20 dB already recovers 2.96 of the 3 dB).
- Stack: outline, M3 holes, J7, E1, E2 identical on power, TX and RX; J7 1-2 +12 V, 3-4 GND everywhere; no E1/E2
  pin driven by two boards (power E2-1; TX E1-5/6/8, E2-3..6; RX E1-10); RP 3.3 V and -3.4 V pins unused.

### Build (all scripts, PCB editor closed)

Everything below in one script: `sh tools/rebuild_rx_pcb.sh` (~15 min).

1. `sh tools/build_rx_board.sh` (setup -> netlist import -> round outline -> stack sockets -> placement)
2. `export_geom_tx.py RX_board/RX_board.kicad_pcb geom.json` -> `python tools/route/route_rxp.py geom.json
   routes.json` (system python, ~10 min) -> `route/apply_routes_rxp.py routes.json RX_board/RX_board.kicad_pcb`
   (GND zones on all four layers) -> `route/rf_fillet.py` (RF corners -> arcs)
3. `kicad-cli pcb drc --format json -o drc.json` -> `tools/rxp_finalize.py RX_board/RX_board.kicad_pcb drc.json`
   (removes the tracks DRC reports as dangling, SMA labels, title) -> `tools/rx_stitch_vias.py` (edge fence +
   grid + gap fill GND vias) -> DRC again -> `tools/place_rx_silk.py` twice (moves colliding reference designators)
4. Fab files: `sh tools/export_fab.sh RX` (gerber zip, CPL, assembly PDFs, KiCad BOM in `RX_board/fab/`)

### Result (2026-11-30)

- DRC 0 errors, 0 unconnected, schematic parity clean. Warnings left: the 3 intended lib_footprint_mismatch on
  the stack sockets J7 / J8 / J9 (as on TX), and the J2 / J3 SMA and U11 silk outlines touching R14 / R23 / R43
  (the fab clips silk on pads). About 660 vias (286 routing / fan-out / RF stitching + 374 board stitching).
- Renders: `RX_board/rx_top.png` (3D), `RX_board/rx_copper.png` (pads, tracks: F orange, B cyan, vias).
- Not reviewed by the user in KiCad yet. Things to look at first: the long B.Cu runs (CAL_EN from E1 pin 10
  to the cal switch, supplies), the IF networks (summing nodes) and the GCPW around the two ADL5380s.
