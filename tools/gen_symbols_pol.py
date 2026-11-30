"""Add the polarimetric-radar symbols to lib/LBand_Radar.kicad_sym (keeps the existing ones).

    python tools/gen_symbols_pol.py

Pin maps verified against the datasheets in datasheets/ (2026-11-30):
  TRF370417  SLWS213A, pin diagram p.1 + Table 1        (VQFN-24 RGE0024B, EP 2.45 mm -> pad 25)
  THS4522    SBOS458H, "Pin Functions: THS4522"         (TSSOP-16 PW)
  PE42520    DOC-73010-4.01, Table 5                    (QFN-16 3x3, EP 1.70 mm -> pad 17)
  GP2S1+     Mini-Circuits, pad connections              (DQ1225 3x3 mm, paddle -> pad 13)
  RDC-20-252-5WX+  Mini-Circuits, pad connections        (TT2315)
Re-running replaces these symbols in place.
"""
import re
from pathlib import Path

from gen_symbols import OUT, pin, rect, poly, symbol


def trf370417():
    g = [rect(-10.16, 12.7, 10.16, -12.7)]
    p = [pin("input", "21", "BBIP", -12.7, 10.16, 0), pin("input", "22", "BBIN", -12.7, 7.62, 0),
         pin("input", "10", "BBQP", -12.7, 2.54, 0), pin("input", "9", "BBQN", -12.7, 0, 0),
         pin("input", "3", "LOP", -12.7, -5.08, 0), pin("input", "4", "LON", -12.7, -7.62, 0),
         pin("output", "16", "RF_OUT", 12.7, 0, 180),
         pin("power_in", "24", "VCC", -2.54, 15.24, 270), pin("power_in", "18", "VCC", 2.54, 15.24, 270)]
    gnd = ["25", "2", "5", "8", "11", "12", "14", "17", "19", "20", "23"]
    for i, n in enumerate(gnd):
        p.append(pin("power_in" if i == 0 else "passive", n, "GND", 0, -15.24, 90, hide=(i != 0)))
    for i, n in enumerate(["1", "6", "7", "13", "15"]):
        p.append(pin("no_connect", n, "NC", 7.62, -3.81 - 1.27 * i, 180, length=0, hide=True))
    return symbol("TRF370417", "U", "TRF370417",
                  "Package_DFN_QFN:QFN-24-1EP_4x4mm_P0.5mm_EP2.5x2.5mm",
                  "https://www.ti.com/lit/ds/symlink/trf370417.pdf",
                  "50 MHz - 6 GHz quadrature modulator, 5 V, baseband CM 1.7 V, single-ended LO in and RF out, VQFN-24",
                  "IQ modulator quadrature upconverter RF", "*QFN*24*1EP*4x4mm*",
                  g, p, ref_xy=(-10.16, 15.24), val_xy=(-10.16, -15.24))


def ths4522():
    g = [rect(-10.16, 15.24, 10.16, -15.24)]
    p = [pin("input", "2", "VIN1+", -12.7, 12.7, 0), pin("input", "3", "VIN1-", -12.7, 10.16, 0),
         pin("input", "4", "VOCM1", -12.7, 7.62, 0), pin("input", "1", "~{PD1}", -12.7, 5.08, 0),
         pin("input", "6", "VIN2+", -12.7, -5.08, 0), pin("input", "7", "VIN2-", -12.7, -7.62, 0),
         pin("input", "8", "VOCM2", -12.7, -10.16, 0), pin("input", "5", "~{PD2}", -12.7, -12.7, 0),
         pin("output", "14", "VOUT1+", 12.7, 12.7, 180), pin("output", "15", "VOUT1-", 12.7, 10.16, 180),
         pin("output", "10", "VOUT2+", 12.7, -5.08, 180), pin("output", "11", "VOUT2-", 12.7, -7.62, 180),
         pin("power_in", "13", "VS+1", -2.54, 17.78, 270), pin("power_in", "9", "VS+2", 2.54, 17.78, 270),
         pin("power_in", "12", "VS-", 0, -17.78, 90), pin("passive", "16", "VS-", 0, -17.78, 90, hide=True)]
    return symbol("THS4522", "U", "THS4522IPW", "Package_SO:TSSOP-16_4.4x5mm_P0.65mm",
                  "https://www.ti.com/lit/ds/symlink/ths4522.pdf",
                  "Dual fully differential amplifier, 145 MHz, rail-to-rail out, 2.5-5.5 V, TSSOP-16",
                  "FDA differential amplifier dual", "TSSOP*16*4.4x5mm*",
                  g, p, ref_xy=(-10.16, 17.78), val_xy=(-10.16, -17.78))


def pe42520():
    g = [rect(-7.62, 7.62, 7.62, -7.62)]
    p = [pin("passive", "7", "RFC", -10.16, 0, 0),
         pin("passive", "2", "RF1", 10.16, 2.54, 180), pin("passive", "11", "RF2", 10.16, -2.54, 180),
         pin("input", "14", "CTRL", -10.16, -2.54, 0), pin("input", "15", "LS", -10.16, -5.08, 0),
         pin("input", "13", "VSS_EXT", -10.16, 5.08, 0),
         pin("power_in", "16", "VDD", 0, 10.16, 270)]
    gnd = ["17", "1", "3", "4", "5", "6", "8", "9", "10", "12"]
    for i, n in enumerate(gnd):
        p.append(pin("power_in" if i == 0 else "passive", n, "GND", 0, -10.16, 90, hide=(i != 0)))
    return symbol("PE42520", "U", "PE42520C-Z", "Package_DFN_QFN:QFN-16-1EP_3x3mm_P0.5mm_EP1.7x1.7mm_ThermalVias",
                  "https://www.psemi.com/pdf/datasheets/pe42520ds.pdf",
                  "SPDT absorptive RF switch 9 kHz-13 GHz, 36 dBm CW, 20 dBm hot switch, LS=0: CTRL=0 RF1 on, CTRL=1 RF2 on, QFN-16 3x3",
                  "RF switch SPDT SOI", "*QFN*16*1EP*3x3mm*",
                  g, p, ref_xy=(-7.62, 10.16), val_xy=(-7.62, -10.16))


def gp2s1():
    g = [rect(-5.08, 5.08, 5.08, -5.08)]
    p = [pin("passive", "2", "S", -7.62, 0, 0),
         pin("passive", "7", "1", 7.62, 2.54, 180), pin("passive", "9", "2", 7.62, -2.54, 180)]
    gnd = ["13", "1", "3", "4", "5", "6", "8", "10", "11", "12"]
    for i, n in enumerate(gnd):
        p.append(pin("power_in" if i == 0 else "passive", n, "GND", 0, -7.62, 90, hide=(i != 0)))
    return symbol("GP2S1+", "PS", "GP2S1+", "LBand_Radar:Mini-Circuits_DQ1225",
                  "https://www.minicircuits.com/pdfs/GP2S1+.pdf",
                  "2-way 0 deg power splitter MMIC 500-2500 MHz, case DQ1225 3x3 mm",
                  "power splitter Wilkinson RF", "*DQ1225*",
                  g, p, ref_xy=(-5.08, 7.62), val_xy=(-5.08, -7.62))


def rdc20():
    g = [rect(-10.16, 5.08, 10.16, -5.08)]
    p = [pin("passive", "1", "IN", -12.7, 0, 0), pin("passive", "6", "OUT", 12.7, 0, 180),
         pin("passive", "3", "CPL", -2.54, -7.62, 90), pin("passive", "4", "TERM", 2.54, -7.62, 90),
         pin("power_in", "2", "GND", -5.08, 7.62, 270), pin("passive", "5", "NC", 5.08, 7.62, 270)]
    return symbol("RDC-20-252-5WX+", "DC", "RDC-20-252-5WX+", "LBand_Radar:Mini-Circuits_TT2315",
                  "https://www.minicircuits.com/pdfs/RDC-20-252-5WX+.pdf",
                  "Directional coupler 20 dB, 30-2500 MHz, 5 W, external 50R termination on pad 4, case TT2315",
                  "directional coupler RF", "*TT2315*",
                  g, p, ref_xy=(-10.16, 10.16), val_xy=(-10.16, -10.16))


def main():
    new = [trf370417(), ths4522(), pe42520(), gp2s1(), rdc20()]
    text = OUT.read_text(encoding="utf-8").rstrip()
    assert text.endswith(")")
    body = text[:-1]
    for s in new:
        name = re.match(r'\(symbol "([^"]+)"', s).group(1)
        start = body.find(f'(symbol "{name}"')
        if start >= 0:                         # replace: cut up to the closing "(embedded_fonts no))"
            end = body.index("(embedded_fonts no))", start) + len("(embedded_fonts no))")
            body = body[:start] + s + body[end:]
        else:
            body = body.rstrip() + "\n" + s + "\n"
    OUT.write_text(body.rstrip() + "\n)\n", encoding="utf-8")
    print(f"updated {OUT}")


if __name__ == "__main__":
    main()
