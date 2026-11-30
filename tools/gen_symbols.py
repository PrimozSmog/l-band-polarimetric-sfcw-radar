"""Generate lib/LBand_Radar.kicad_sym (KiCad 10 symbol library).

Pin maps live in the tables below. Edit them and re-run:
    python tools/gen_symbols.py
Symbols marked UNVERIFIED must be checked against the manufacturer
datasheet before PCB layout.
"""
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "lib" / "LBand_Radar.kicad_sym"


# --- tiny S-expression helpers -------------------------------------------------

def q(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def font(size=1.27):
    return f"(effects (font (size {size} {size})))"


def prop(name, value, x=0.0, y=0.0, hide=False, justify=None):
    j = f" (justify {justify})" if justify else ""
    h = " (hide yes)" if hide else ""
    return (f"(property {q(name)} {q(value)} (at {x:g} {y:g} 0) (show_name no) "
            f"(do_not_autoplace no){h} (effects (font (size 1.27 1.27)){j}))")


def pin(etype, num, name, x, y, angle, length=2.54, hide=False):
    h = " (hide yes)" if hide else ""
    return (f"(pin {etype} line (at {x:g} {y:g} {angle}) (length {length:g}){h} "
            f"(name {q(name)} {font()}) (number {q(num)} {font()}))")


def rect(x1, y1, x2, y2):
    return (f"(rectangle (start {x1:g} {y1:g}) (end {x2:g} {y2:g}) "
            f"(stroke (width 0.254) (type default)) (fill (type background)))")


def poly(pts):
    p = " ".join(f"(xy {x:g} {y:g})" for x, y in pts)
    return (f"(polyline (pts {p}) (stroke (width 0.254) (type default)) "
            f"(fill (type background)))")


def symbol(name, ref, value, footprint, datasheet, descr, keywords, fp_filter,
           graphics, pins, ref_xy, val_xy, hide_pin_names=False):
    pn = "(pin_names (offset 1.016) (hide yes))" if hide_pin_names else "(pin_names (offset 1.016))"
    body = [
        f"(symbol {q(name)}",
        pn,
        "(exclude_from_sim no) (in_bom yes) (on_board yes) (in_pos_files yes)",
        "(duplicate_pin_numbers_are_jumpers no)",
        prop("Reference", ref, *ref_xy, justify="left"),
        prop("Value", value, *val_xy, justify="left"),
        prop("Footprint", footprint, hide=True),
        prop("Datasheet", datasheet, hide=True),
        prop("Description", descr, hide=True),
        prop("ki_keywords", keywords, hide=True),
        prop("ki_fp_filters", fp_filter, hide=True),
        f"(symbol {q(name + '_0_1')} " + " ".join(graphics) + ")",
        f"(symbol {q(name + '_1_1')} " + " ".join(pins) + ")",
        "(embedded_fonts no))",
    ]
    return "\n".join(body)


# --- PSA4-5043+  (Mini-Circuits LNA, SOT-343, case MMM1362) --------------------
# Verified against PSA4-5043+ datasheet Rev. D, "Simplified schematic and pin description":
#   pin 3 = RF-IN, pin 1 = RF-OUT & DC-IN, pins 2,4 = GND
def psa4():
    g = [poly([(-5.08, 5.08), (5.08, 0), (-5.08, -5.08), (-5.08, 5.08)])]
    p = [
        pin("input", "3", "RF_IN", -7.62, 0, 0),
        pin("output", "1", "RF_OUT/VD", 7.62, 0, 180),
        pin("power_in", "2", "GND", 0, -7.62, 90, length=5.08),
        pin("passive", "4", "GND", 0, -7.62, 90, length=5.08, hide=True),
    ]
    return symbol(
        "PSA4-5043+", "U", "PSA4-5043+",
        "Package_TO_SOT_SMD:SOT-343_SC-70-4",
        "https://www.minicircuits.com/pdfs/PSA4-5043+.pdf",
        "Ultra-low-noise E-pHEMT MMIC amplifier, 50-4000 MHz, 18.4 dB, NF 0.75 dB, "
        "+3..+5 V via RF choke on RF_OUT, SOT-343 (MMM1362)",
        "LNA MMIC amplifier RF Mini-Circuits", "SOT?343*",
        g, p, ref_xy=(1.27, 5.08), val_xy=(1.27, -5.08), hide_pin_names=True)


# --- AD8130  (differential receiver amplifier, SOIC-8) ------------------------
# Verified against AD8129/AD8130 datasheet Rev. C, Figure 1 (connection diagram).
# NOTE: differs from the first handoff (docs/archive/HANDOFF_2026-11-23.md) (pins 2, 3, 8 were wrong there).
# PD is active low; VIH = +VS - 1.5 V, so tie to +VS to enable.
# Single +5 V supply: output swing only 1.1..3.9 V, input CM range 1.25..3.8 V.
AD8130_PINS = {
    "+IN": "1", "-VS": "2", "PD": "3", "REF": "4",
    "FB": "5", "OUT": "6", "+VS": "7", "-IN": "8",
}


def ad8130():
    P = AD8130_PINS
    g = [rect(-7.62, 7.62, 7.62, -7.62)]
    p = [
        pin("input", P["+IN"], "+IN", -10.16, 2.54, 0),
        pin("input", P["-IN"], "-IN", -10.16, -2.54, 0),
        pin("output", P["OUT"], "OUT", 10.16, 2.54, 180),
        pin("input", P["FB"], "FB", 10.16, -2.54, 180),
        pin("power_in", P["+VS"], "+VS", -2.54, 10.16, 270),
        pin("input", P["PD"], "~{PD}", 2.54, 10.16, 270),
        pin("power_in", P["-VS"], "-VS", -2.54, -10.16, 90),
        pin("input", P["REF"], "REF", 2.54, -10.16, 90),
    ]
    return symbol(
        "AD8130", "U", "AD8130",
        "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
        "https://www.analog.com/media/en/technical-documentation/data-sheets/AD8129_8130.pdf",
        "270 MHz differential receiver amplifier, G>=1 stable, PD active low, SOIC-8",
        "differential receiver amplifier", "SOIC*3.9x4.9mm*P1.27mm*",
        g, p, ref_xy=(-7.62, 10.16), val_xy=(-7.62, -12.7))


# --- ADL5380  (IQ demodulator, 24-lead LFCSP 4x4 mm + EP) ----------------------
# Verified against ADL5380 datasheet Rev. C, Table 3 / Figure 2.
# NOTE: differs substantially from the first handoff (RF/LO/ENBL/ADJ pins were wrong there).
# RF and LO inputs are DIFFERENTIAL (drive through 1:1 balun, ac-coupled).
# ENBL: low or open = fully enabled, high = partial power-down.
# ADJ: 1.5 k to VS for < 3 GHz (BB common mode ~2.5 V).
# EP is pad 25 in the KiCad QFN/LFCSP footprints.
ADL5380_GND = ["1", "2", "5", "8", "11", "14", "17", "18", "20", "23", "25"]
ADL5380_VCC = ["6", "13", "24"]
ADL5380_NC = ["12"]
ADL5380_SIG = {  # name: (number, type, side, y)
    "RFIP": ("22", "input", "L", 7.62),
    "RFIN": ("21", "input", "L", 5.08),
    "LOIP": ("9", "input", "L", 0),
    "LOIN": ("10", "input", "L", -2.54),
    "ENBL": ("7", "input", "L", -5.08),
    "ADJ": ("19", "passive", "L", -7.62),
    "IHI": ("3", "output", "R", 7.62),
    "ILO": ("4", "output", "R", 5.08),
    "QHI": ("16", "output", "R", -5.08),
    "QLO": ("15", "output", "R", -7.62),
}


def adl5380():
    g = [rect(-10.16, 10.16, 10.16, -10.16)]
    p = []
    for name, (num, et, side, y) in ADL5380_SIG.items():
        if side == "L":
            p.append(pin(et, num, name, -12.7, y, 0))
        else:
            p.append(pin(et, num, name, 12.7, y, 180))
    for i, num in enumerate(ADL5380_VCC):
        p.append(pin("power_in", num, "VCC", -2.54 + 2.54 * i, 12.7, 270))
    for i, num in enumerate(ADL5380_GND):
        p.append(pin("power_in" if i == 0 else "passive", num, "GND",
                     0, -12.7, 90, hide=(i != 0)))
    for i, num in enumerate(ADL5380_NC):
        p.append(pin("no_connect", num, "NC", -2.54 + 5.08 * i, -2.54, 90, hide=True))
    return symbol(
        "ADL5380", "U", "ADL5380",
        "Package_DFN_QFN:QFN-24-1EP_4x4mm_P0.5mm_EP2.15x2.15mm_ThermalVias",
        "https://www.analog.com/media/en/technical-documentation/data-sheets/ADL5380.pdf",
        "400-6000 MHz quadrature (IQ) demodulator, differential RF/LO inputs, single +5 V, "
        "ENBL low = on, LFCSP-24 4x4 mm CP-24-8 (eval land: EP 82 mil sq, 9 vias)",
        "IQ demodulator quadrature mixer RF", "LFCSP*24*4x4mm*P0.5mm*",
        g, p, ref_xy=(-10.16, 15.24), val_xy=(-10.16, -15.24))


# --- TCM1-63AX+  (Mini-Circuits 1:1 balun, 10-6000 MHz, case DB1627) ----------
# Verified against TCM1-63AX+ datasheet Rev. C, "Pin connections" (config K):
#   3 = primary dot (unbalanced in), 2 = primary / GND, 6 = secondary dot,
#   4 = secondary, 1,5 = not used. Both windings are DC paths (30 mA max).
def tcm1_63ax():
    g = [rect(-5.08, 5.08, 5.08, -5.08),
         "(polyline (pts (xy -0.635 3.81) (xy -0.635 -3.81)) (stroke (width 0.254) (type default)) (fill (type none)))",
         "(polyline (pts (xy 0.635 3.81) (xy 0.635 -3.81)) (stroke (width 0.254) (type default)) (fill (type none)))",
         "(circle (center -3.302 3.556) (radius 0.381) (stroke (width 0) (type default)) (fill (type outline)))",
         "(circle (center 3.302 3.556) (radius 0.381) (stroke (width 0) (type default)) (fill (type outline)))"]
    p = [
        pin("passive", "3", "PRI", -7.62, 2.54, 0),
        pin("passive", "2", "PRI_GND", -7.62, -2.54, 0),
        pin("passive", "6", "SEC", 7.62, 2.54, 180),
        pin("passive", "4", "SEC", 7.62, -2.54, 180),
        pin("no_connect", "1", "NC", -2.54, 0, 0, length=0, hide=True),
        pin("no_connect", "5", "NC", 2.54, 0, 180, length=0, hide=True),
    ]
    return symbol(
        "TCM1-63AX+", "T", "TCM1-63AX+",
        "RF_Mini-Circuits:Mini-Circuits_DB1627",
        "https://www.minicircuits.com/pdfs/TCM1-63AX+.pdf",
        "1:1 RF transformer / balun, 10-6000 MHz, unbalanced pin 3 to balanced 6/4, case DB1627",
        "balun transformer RF Mini-Circuits", "Mini?Circuits*DB1627*",
        g, p, ref_xy=(-5.08, 7.62), val_xy=(-5.08, -7.62), hide_pin_names=True)


# --- LMX2594  (TI wideband PLL with VCO, 40-pin VQFN RHA, 6 x 6 mm) ------------
# Verified against LMX2594 datasheet SNAS696C, section 5 "Pin Functions".
# GND: 2, 4, 25, 31, 34, 39, 40 (VCO ground), 6, 14 (digital), 13 (charge pump), 41 = DAP.
LMX_L = [("1", "CE", "input", 15.24), ("8", "OSCinP", "input", 10.16), ("9", "OSCinM", "input", 7.62),
         ("16", "SCK", "input", 2.54), ("17", "SDI", "input", 0), ("24", "CSB", "input", -2.54),
         ("5", "SYNC", "input", -7.62), ("28", "SysRefReq", "input", -10.16),
         ("30", "RampClk", "input", -12.7), ("32", "RampDir", "input", -15.24)]
LMX_R = [("23", "RFoutAP", "output", 15.24), ("22", "RFoutAM", "output", 12.7),
         ("19", "RFoutBP", "output", 7.62), ("18", "RFoutBM", "output", 5.08),
         ("20", "MUXout", "output", 0), ("12", "CPout", "output", -7.62), ("35", "Vtune", "input", -10.16)]
LMX_T = [("7", "VccDIG", -12.7), ("11", "VccCP", -7.62), ("15", "VccMASH", -2.54),
         ("21", "VccBUF", 2.54), ("26", "VccVCO2", 7.62), ("37", "VccVCO", 12.7)]
LMX_B = [("3", "VbiasVCO", -12.7), ("10", "VregIN", -10.16), ("27", "VbiasVCO2", -7.62),
         ("29", "VrefVCO2", -5.08), ("33", "VbiasVARAC", -2.54), ("36", "VrefVCO", 0),
         ("38", "VregVCO", 2.54)]
LMX_GND = ["41", "2", "4", "6", "13", "14", "25", "31", "34", "39", "40"]


def lmx2594():
    g = [rect(-15.24, 20.32, 15.24, -20.32)]
    p = []
    for num, name, et, y in LMX_L:
        p.append(pin(et, num, name, -17.78, y, 0))
    for num, name, et, y in LMX_R:
        p.append(pin(et, num, name, 17.78, y, 180))
    for num, name, x in LMX_T:
        p.append(pin("power_in", num, name, x, 22.86, 270))
    for num, name, x in LMX_B:
        p.append(pin("passive", num, name, x, -22.86, 90))
    for i, num in enumerate(LMX_GND):
        p.append(pin("power_in" if i == 0 else "passive", num, "GND", 10.16, -22.86, 90, hide=(i != 0)))
    return symbol(
        "LMX2594", "U", "LMX2594RHA",
        "Package_DFN_QFN:Texas_RHA0040B_VQFN-40-1EP_6x6mm_P0.5mm_EP4.15x4.15mm",
        "https://www.ti.com/lit/ds/symlink/lmx2594.pdf",
        "15 GHz wideband PLL synthesizer with integrated VCO, two differential outputs, "
        "SPI, 3.3 V, VQFN-40 RHA 6x6 mm (RHA0040H: EP 4.5 mm)",
        "PLL synthesizer VCO RF frequency", "*QFN*1EP*6x6mm*P0.5mm*",
        g, p, ref_xy=(-15.24, 25.4), val_xy=(-15.24, -25.4))


def main():
    syms = [adl5380(), ad8130(), psa4(), tcm1_63ax(), lmx2594()]
    text = ("(kicad_symbol_lib\n(version 20251024)\n(generator \"lband_gen_symbols\")\n"
            "(generator_version \"10.0\")\n" + "\n".join(syms) + "\n)\n")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
