# Datasheets used

The PDFs live in `datasheets/` locally (new parts) or in the base project's `datasheets/` (parts reused from
the single-polarization radar). They are not redistributed in this repository (manufacturer copyright).
Download them from the manufacturers:

| Part | Used on | Document |
|---|---|---|
| TRF370417 IQ (SSB) modulator | RX (LO) | TI SLWS213A |
| THS4521 fully differential amplifier | RX (DAC drivers) | TI THS4521 / THS4522 / THS4524 datasheet |
| PE42520 SPDT (absorptive, 9 kHz–13 GHz) | TX (TX-H / TX-V), RX (cal switch) | pSemi DOC-73010 |
| GP2S1+ 2-way splitter (DQ1225) | RX (LO split, cal split) | Mini-Circuits GP2S1+ |
| RDC-20-252-5WX+ 20 dB coupler (TT2315) | TX (loopback sample) | Mini-Circuits RDC-20-252-5WX+ |
| SYPS-2-252+ splitter | (candidate, not used) | Mini-Circuits SYPS-2-252+ |
| TPS7A3301 negative LDO | RX (-4.5 V) | TI TPS7A33 datasheet |
| ADL5380 IQ demodulator | RX (x2) | Analog Devices ADL5380 datasheet |
| AD8130 differential receiver | RX (x2) | Analog Devices AD8129 / AD8130 datasheet |
| PSA4-5043+ amplifier | RX (2 x LNA, LO amp) | Mini-Circuits PSA4-5043+ |
| TCM1-63AX+ balun (DB1627) | RX (4x), TX | Mini-Circuits TCM1-63AX+ |
| HFCN-440+ / LFCN-2500+ filters (FV1206) | RX, TX | Mini-Circuits HFCN-440+, LFCN-2500+ |
| LMX2594 synthesizer | TX | TI SNAS696C and SNAU210B (LMX2594EVM user's guide) |
| PHA-1H+ amplifier | TX (PA) | Mini-Circuits PHA-1H+ |
| TG2520SMN 50 MHz TCXO | TX | Epson TG2520SMN (X1G0054210322) |
| LMR33630B buck | RX, TX, power | TI LMR33630 datasheet |
| LT3045 LDO | RX (3x), TX | Analog Devices LT3045 datasheet |
| TPS60403 charge pump | RX | TI TPS60400 family datasheet |
| Coilcraft 1812SMS / XAL6030 / 0402HP / 0805LS | RX, TX, power | Coilcraft datasheets |
| Samtec ESQ / SSQ stacking sockets | all boards | Samtec ESQ-1xx, SSQ-1xx drawings |
| Red Pitaya STEMlab 125-14 3D model, extension template | stack | Red Pitaya `3D_STEM_125-14_v1.0`, `RPEM_Template1_Dimensions.pdf` |

analog.com was not reachable from the design machine (2026-11-30); the ADI datasheets above come from the base
project.
