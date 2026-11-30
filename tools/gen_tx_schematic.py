"""Generate TX_board/TX_board.kicad_sch (KiCad 10) from the netlist described below.

    python tools/gen_symbols.py        # library first
    python tools/gen_tx_schematic.py   # writes the schematic + expected_nets.json

Reuses the schematic builder of gen_rx_schematic.py. Every connection is a wire
stub + net label (GND = power symbol); tools/check_netlist.py compares KiCad's
netlist with TX_board/expected_nets.json.

NOTE: this regenerates the whole sheet and gives every symbol a new UUID, so it
breaks the link to an existing PCB. Once the PCB exists, edit the .kicad_sch.

Design (decided 2026-11-24, see PROGRESS.md):
  50 MHz TCXO -> LMX2594 OSCin (doubler -> fPD 100 MHz, TI EVM loop filter)
  OUTA (diff) -> balun -> pad -> PHA-1H+ -> LFCN-2500+ -> SMA TX OUT (up to ~+20 dBm)
  OUTB (diff) -> balun -> pad -> SMA LO OUT -> RX board J2
  12 V (J7 stack) -> fuse/diode -> LMR33630B 5.65 V -> LT3045 3.3 V (LMX, XO)
                                                     -> LT3045 5.0 V (PA, EN = PA_EN GPIO)
  SPI on E2 pins 3-6, PA_EN on E1 pin 5 (DIO1_P), LMX CE on E1 pin 6 (DIO1_N)
"""
import json
from pathlib import Path

import gen_rx_schematic as g
from gen_rx_schematic import Sch, Sym

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "TX_board" / "TX_board.kicad_sch"
EXPECTED = ROOT / "TX_board" / "expected_nets.json"
g.PROJECT = "TX_board"

C0402, C0603, C0805 = g.C0402, g.C0603, g.C0805
C1210 = "Capacitor_SMD:C_1210_3225Metric"
R0402, L0603, SMA = g.R0402, g.L0603, g.SMA
L0402 = "Inductor_SMD:L_0402_1005Metric"
LED0603 = "LED_SMD:LED_0603_1608Metric"
TP = "TestPoint:TestPoint_Pad_D1.0mm"


class TxSch(Sch):
    def write(self, path):
        doc = [Sym("kicad_sch"), [Sym("version"), Sym("20260101")], [Sym("generator"), "eeschema"],
               [Sym("generator_version"), "10.0"], [Sym("uuid"), self.root_uuid],
               [Sym("paper"), "A3"],
               [Sym("title_block"), [Sym("title"), "L-Band SFCW Radar - TX Board"],
                [Sym("date"), "2026-11-24"], [Sym("rev"), "0.1"],
                [Sym("company"), "FERI, University of Maribor"],
                [Sym("comment"), 1, "LMX2594 synthesizer 500-2500 MHz, 50 MHz TCXO, PA PHA-1H+ (switchable), 12 V input"],
                [Sym("comment"), 2, "OUTA -> balun -> PA -> LPF -> TX OUT; OUTB -> LO OUT (to RX board J2)"],
                [Sym("comment"), 3, "Author: Primoz Smogavec"]],
               [Sym("lib_symbols")] + list(self.lib_symbols.values())]
        doc += self.items
        doc += [[Sym("sheet_instances"), [Sym("path"), "/", [Sym("page"), "1"]]],
                [Sym("embedded_fonts"), Sym("no")]]
        path.write_text(g.ser(doc) + "\n", encoding="utf-8")


def build():
    s = TxSch()
    count = {"D": 1}          # D1 = input Schottky (placed by hand)

    def ref(prefix):
        count[prefix] = count.get(prefix, 0) + 1
        return f"{prefix}{count[prefix]}"

    def two(kind, prefix, val, x, y, top, bot, fp, **kw):
        """Vertical two-pin part: pin 1 to `top`, pin 2 to `bot`."""
        r = ref(prefix)
        s.add(kind, r, val, x, y, 0, fp, **kw)
        s.net(r, "1", top); s.net(r, "2", bot)
        return r

    def C(val, x, y, top, bot="GND", fp=C0402, **kw):
        return two("Device:C", "C", val, x, y, top, bot, fp, **kw)

    def R(val, x, y, top, bot, fp=R0402, **kw):
        return two("Device:R", "R", val, x, y, top, bot, fp, **kw)

    def FB(x, y, top, bot, **kw):
        return two("Device:FerriteBead_Small", "FB", "BLM18PG221SN1", x, y, top, bot, L0603, hide_value=True, **kw)

    def row(x0, y, parts, dx=7.62):
        """parts: list of callables(x, y)"""
        for i, f in enumerate(parts):
            f(x0 + i * dx, y)

    # ============================ POWER (top) ===============================
    s.text("POWER: 12 V (J7 stack) -> LMR33630B 5.65 V -> LT3045 3.3 V (LMX2594, XO) / LT3045 5.0 V (PA, switched)", 20, 18)
    s.add("Connector_Generic:Conn_01x04", "J7", "12V_STACK", 25.4, 40.64, 180,
          "Connector_PinSocket_2.54mm:PinSocket_1x04_P2.54mm_Vertical",
          fields={"Description": "Private 12 V stack header, pass-through (power board below -> RX board above); long-tail socket on the underside"})
    s.nets("J7", {"1": "+12V_IN", "2": "+12V_IN", "3": "GND", "4": "GND"})
    two("Device:Polyfuse", "F", "0.5A hold", 45.72, 40.64, "+12V_IN", "F_OUT", "Fuse:Fuse_1206_3216Metric",
        fields={"Description": "Resettable fuse, 0.5 A hold, 16 V"})
    s.add("Device:D_Schottky", "D1", "SS24", 55.88, 40.64, 90, "Diode_SMD:D_SMA",
          fields={"Description": "Reverse-polarity protection, 2 A 40 V Schottky"})
    s.nets("D1", {"2": "F_OUT", "1": "VIN12"})
    row(66.04, 40.64, [lambda x, y: C("10u/25V", x, y, "VIN12", fp=C1210),
                       lambda x, y: C("220n", x, y, "VIN12")])

    s.add("Regulator_Switching:LMR33630BDDA", "U3", "LMR33630BDDA", 104.14, 43.18, 0)
    s.nets("U3", {"2": "VIN12", "3": "VIN12", "1": "GND", "6": "BUCK_VCC",
                  "7": "BUCK_BOOT", "5": "BUCK_FB", "8": "BUCK_SW"})
    s.nc("U3", "4")
    row(127.0, 40.64, [lambda x, y: C("1u", x, y, "BUCK_VCC", fp=C0603),
                       lambda x, y: C("100n", x, y, "BUCK_BOOT", "BUCK_SW"),
                       lambda x, y: two("Device:L", "L", "3.3uH", x, y, "BUCK_SW", "BUCK_OUT",
                                        "Inductor_SMD:L_Coilcraft_XAL6030-XXX",
                                        fields={"Description": "Buck inductor, shielded",
                                                "MPN": "Coilcraft XAL6030-332MEC"}),
                       lambda x, y: R("100k", x, y, "BUCK_OUT", "BUCK_FB"),
                       lambda x, y: R("21.5k", x, y, "BUCK_FB", "GND"),
                       lambda x, y: C("22u/16V", x, y, "BUCK_OUT", fp=C1210),
                       lambda x, y: C("22u/16V", x, y, "BUCK_OUT", fp=C1210)])
    s.text("VOUT = 1 V x (1 + 100k/21.5k) = 5.65 V; 1.4 MHz; ripple (12-5.65)x0.47/(1.4 MHz x 3.3 uH) = 0.65 A", 90, 62, 1.27)

    # LDO A: 3.3 V for LMX2594 + XO
    row(185.42, 40.64, [lambda x, y: FB(x, y, "BUCK_OUT", "VIN_3V3"),
                        lambda x, y: C("10u/25V", x, y, "VIN_3V3", fp=C0805),
                        lambda x, y: C("100n", x, y, "VIN_3V3")])
    s.add("Regulator_Linear:LT3045xMSE", "U4", "LT3045EMSE", 226.06, 43.18, 0)
    s.nets("U4", {"1": "VIN_3V3", "4": "VIN_3V3", "6": "GND", "8": "SET_3V3", "9": "GND",
                  "7": "PGFB_3V3", "10": "+3V3", "11": "+3V3"})
    s.nc("U4", "5")
    row(246.38, 40.64, [lambda x, y: R("33.2k 0.1%", x, y, "SET_3V3", "GND"),
                        lambda x, y: C("4.7u", x, y, "SET_3V3", fp=C0603),
                        lambda x, y: R("90.9k", x, y, "+3V3", "PGFB_3V3"),
                        lambda x, y: R("10k", x, y, "PGFB_3V3", "GND"),
                        lambda x, y: C("10u", x, y, "+3V3", fp=C0805),
                        lambda x, y: R("1k", x, y, "+3V3", "LED_PWR"),
                        lambda x, y: two("Device:LED", "D", "GRN", x, y, "GND", "LED_PWR", LED0603)])
    s.text("3.3 V: 100 uA x 33.2k = 3.32 V; PGFB 0.3 V x (1 + 90.9k/10k) = 3.03 V (fast start-up)", 185, 62, 1.27)

    # LDO B: 5.0 V for PA, enabled by PA_EN (Red Pitaya GPIO, default off)
    row(299.72, 40.64, [lambda x, y: FB(x, y, "BUCK_OUT", "VIN_PA"),
                        lambda x, y: C("10u/25V", x, y, "VIN_PA", fp=C0805),
                        lambda x, y: C("100n", x, y, "VIN_PA")])
    s.add("Regulator_Linear:LT3045xMSE", "U5", "LT3045EMSE", 337.82, 43.18, 0)
    s.nets("U5", {"1": "VIN_PA", "4": "PA_EN", "6": "GND", "8": "SET_PA", "9": "GND",
                  "7": "PGFB_PA", "10": "+5V_PA", "11": "+5V_PA"})
    s.nc("U5", "5")
    row(358.14, 40.64, [lambda x, y: R("49.9k 0.1%", x, y, "SET_PA", "GND"),
                        lambda x, y: C("4.7u", x, y, "SET_PA", fp=C0603),
                        lambda x, y: R("143k", x, y, "+5V_PA", "PGFB_PA"),
                        lambda x, y: R("10k", x, y, "PGFB_PA", "GND"),
                        lambda x, y: C("10u", x, y, "+5V_PA", fp=C0805),
                        lambda x, y: R("1k", x, y, "+5V_PA", "LED_TX"),
                        lambda x, y: two("Device:LED", "D", "RED", x, y, "GND", "LED_TX", LED0603,
                                         fields={"Description": "TX ON indicator (PA powered)"})])
    s.text("PA 5.0 V: 100 uA x 49.9k = 4.99 V; EN/UV on at 1.24 V; PA_EN low / floating = PA off", 297, 62, 1.27)

    # ============================ LMX2594 (centre) ===========================
    xl, yl = 200.66, 160.02
    s.text("LMX2594 (TI SNAS696C Fig. 51 / LMX2594EVM)", 170, 122)
    s.add("LBand_Radar:LMX2594", "U1", "LMX2594RHA", xl, yl, 0)
    s.nets("U1", {"1": "LMX_CE", "8": "OSCINP", "9": "OSCINM", "16": "LMX_SCK", "17": "LMX_SDI",
                  "24": "LMX_CSB", "5": "GND", "28": "GND", "30": "GND", "32": "GND",
                  "23": "OUTAP", "22": "OUTAM", "19": "OUTBP", "18": "OUTBM", "20": "MUXOUT",
                  "12": "CPOUT", "35": "VTUNE",
                  "7": "+3V3_DIG", "11": "+3V3_DIG", "15": "+3V3_DIG", "21": "+3V3_RF",
                  "26": "+3V3_VCO", "37": "+3V3_VCO",
                  "3": "VBIASVCO", "10": "VREGIN", "27": "VBIASVCO2", "29": "VREFVCO2",
                  "33": "VBIASVARAC", "36": "VREFVCO", "38": "VREGVCO", "41": "GND"})
    # supply split (datasheet sec. 9: ferrite per supply group reduces spurs)
    s.text("3.3 V split", 20, 82)
    row(22.86, 96.52, [lambda x, y: FB(x, y, "+3V3", "+3V3_VCO"),
                       lambda x, y: FB(x, y, "+3V3", "+3V3_DIG"),
                       lambda x, y: FB(x, y, "+3V3", "+3V3_RF"),
                       lambda x, y: C("10u", x, y, "+3V3_VCO", fp=C0805),
                       lambda x, y: C("10u", x, y, "+3V3_DIG", fp=C0805),
                       lambda x, y: C("10u", x, y, "+3V3_RF", fp=C0805),
                       lambda x, y: R("10", x, y, "+3V3", "+3V3_XO"),
                       lambda x, y: C("1u", x, y, "+3V3_XO", fp=C0603),
                       lambda x, y: C("100n", x, y, "+3V3_XO")])
    # pin decoupling (Fig. 51 values)
    s.text("LMX2594 pin decoupling (close to pins)", 96, 82)
    row(99.06, 96.52, [lambda x, y: C("1u", x, y, "+3V3_DIG", fp=C0603, fields={"Description": "VccDIG pin 7"}),
                       lambda x, y: C("1u", x, y, "+3V3_DIG", fp=C0603, fields={"Description": "VccCP pin 11"}),
                       lambda x, y: C("1u", x, y, "+3V3_DIG", fp=C0603, fields={"Description": "VccMASH pin 15"}),
                       lambda x, y: C("100n", x, y, "+3V3_RF", fields={"Description": "VccBUF pin 21"}),
                       lambda x, y: C("1u", x, y, "+3V3_VCO", fields={"Description": "VccVCO2 pin 26, 0402 (crowded corner)"}),
                       lambda x, y: C("1u", x, y, "+3V3_VCO", fp=C0603, fields={"Description": "VccVCO pin 37"}),
                       lambda x, y: C("1u", x, y, "VREGIN", fp=C0603),
                       lambda x, y: C("10u", x, y, "VBIASVCO", fp=C0805),
                       lambda x, y: C("1u", x, y, "VBIASVCO2", fields={"Description": "0402 (crowded corner)"}),
                       lambda x, y: C("10u", x, y, "VREFVCO2", fields={"Description": "VrefVCO2 pin 29: 10 uF per the LMX2594 pin table; 0402 6.3 V X5R (crowded corner)"}),
                       lambda x, y: C("10u", x, y, "VBIASVARAC", fp=C0805),
                       lambda x, y: C("10u", x, y, "VREFVCO", fp=C0805),
                       lambda x, y: C("1u", x, y, "VREGVCO", fp=C0603)])

    # ============================ REFERENCE ==================================
    s.text("REFERENCE: 50 MHz TCXO (clipped sine ~0.8 Vpp) -> AC coupling -> OSCinP; LMX doubler -> fPD 100 MHz", 20, 130)
    s.add("Oscillator:TG2520SMN-xx.xxxxxxMhz-xxxxNM", "Y1", "50MHz TCXO", 40.64, 160.02, 0,
          fields={"Description": "50 MHz TCXO, 0.5 ppm, clipped sine, 3.3 V, 2.5x2.0 mm",
                  "MPN": "Epson X1G0054210322 (TG2520SMN 50.000000MHz)"})
    s.nets("Y1", {"2": "GND", "3": "XO_OUT", "4": "+3V3_XO"})
    s.nc("Y1", "1")
    row(60.96, 160.02, [lambda x, y: R("0", x, y, "XO_OUT", "REF_A"),
                        lambda x, y: R("DNP", x, y, "REF_A", "GND", dnp=True,
                                       fields={"Description": "Optional TCXO load (spec: 10k // 10 pF)"}),
                        lambda x, y: C("100n", x, y, "REF_A", "OSCINP"),
                        lambda x, y: C("100n", x, y, "OSCINM", "GND")])
    count["R"] += 1                       # R14 (old REF IN option) retired; keep later numbers stable

    # ============================ LOOP FILTER ================================
    s.text("LOOP FILTER (LMX2594EVM: fPD 200 MHz, 15 mA, ~285 kHz BW)", 250, 196)
    row(254.0, 210.82, [lambda x, y: C("390p C0G", x, y, "CPOUT", fields={"Description": "C1_LF, close to pin 12"}),
                        lambda x, y: R("68", x, y, "CPOUT", "LF_R2", fields={"Description": "R2_LF"}),
                        lambda x, y: C("68n", x, y, "LF_R2", fp=C0603, fields={"Description": "C2_LF"}),
                        lambda x, y: R("0", x, y, "CPOUT", "LF_3", fields={"Description": "R3_LF"}),
                        lambda x, y: C("DNP", x, y, "LF_3", dnp=True, fields={"Description": "C3_LF (open)"}),
                        lambda x, y: R("18", x, y, "LF_3", "VTUNE", fields={"Description": "R4_LF"}),
                        lambda x, y: C("1.8n C0G", x, y, "VTUNE", fields={"Description": "C4_LF, close to pin 35"})])
    s.add("Connector:TestPoint", "TP1", "VTUNE", 312.42, 205.74, 0, TP)
    s.net("TP1", "1", "VTUNE")
    s.add("Connector:TestPoint", "TP2", "MUXOUT", 320.04, 205.74, 0, TP)
    s.net("TP2", "1", "MUXOUT")

    # ============================ RF OUTPUTS =================================
    s.text("OUTA: 50R pull-ups + 18 nH feed (Fig. 51), differential -> balun (+3 dB, even harmonics cancel)", 240, 82)
    row(246.38, 96.52, [lambda x, y: R("49.9", x, y, "PU_A", "OUTAP"),
                        lambda x, y: R("49.9", x, y, "PU_A", "OUTAM"),
                        lambda x, y: two("Device:L", "L", "18nH", x, y, "+3V3_RF", "PU_A", L0402),
                        lambda x, y: C("10n", x, y, "PU_A"),
                        lambda x, y: C("100p", x, y, "OUTAP", "BAL_P"),
                        lambda x, y: C("100p", x, y, "OUTAM", "BAL_N"),
                        lambda x, y: R("49.9", x, y, "PU_B", "OUTBP"),
                        lambda x, y: R("49.9", x, y, "PU_B", "OUTBM"),
                        lambda x, y: two("Device:L", "L", "18nH", x, y, "+3V3_RF", "PU_B", L0402),
                        lambda x, y: C("10n", x, y, "PU_B"),
                        lambda x, y: C("100p", x, y, "OUTBP", "LOB_P"),
                        lambda x, y: C("100p", x, y, "OUTBM", "LOB_N")])
    # OUTB differential into its own balun too: both pins equally loaded, +3 dB, no stub
    s.add("LBand_Radar:TCM1-63AX+", "T2", "TCM1-63AX+", 375.92, 96.52, 0)
    s.nets("T2", {"6": "LOB_P", "4": "LOB_N", "3": "LO_A", "2": "GND"})

    s.text("TX: balun -> pi pad -> PHA-1H+ (13.8 dB @ 2 GHz, P1dB +22 dBm) -> LPF 2.5 GHz -> TX OUT", 250, 132)
    s.add("LBand_Radar:TCM1-63AX+", "T1", "TCM1-63AX+", 266.7, 152.4, 0)
    s.nets("T1", {"6": "BAL_P", "4": "BAL_N", "3": "TXA", "2": "GND"})
    row(281.94, 152.4, [lambda x, y: R("0", x, y, "TXA", "PA_PAD",
                                       fields={"Description": "Pi pad series arm (3 dB: 17.6R, 6 dB: 37.4R)"}),
                        lambda x, y: R("DNP", x, y, "TXA", "GND", dnp=True, fields={"Description": "Pi pad shunt (3 dB: 292R, 6 dB: 150R)"}),
                        lambda x, y: R("DNP", x, y, "PA_PAD", "GND", dnp=True, fields={"Description": "Pi pad shunt (3 dB: 292R, 6 dB: 150R)"}),
                        lambda x, y: C("100p", x, y, "PA_PAD", "PA_IN")])
    s.add("RF_Amplifier:PHA-1H", "U2", "PHA-1H+", 320.04, 152.4, 0,
          fields={"Description": "Mini-Circuits PHA-1H+ 0.05-6 GHz amplifier, 5 V 132 mA, SOT-89 (DF782)"})
    s.nets("U2", {"1": "PA_IN", "2": "GND", "3": "PA_OUT"})
    # PA bias: same two-section choke as the RX LNA
    row(337.82, 152.4, [lambda x, y: two("Device:L", "L", "33nH", x, y, "PA_L", "PA_OUT", L0402,
                                         fields={"Description": "RF choke, RF side: SRF 3.6 GHz, 620 mA",
                                                 "MPN": "Murata LQW15AN33NG80D"}),
                        lambda x, y: two("Device:L", "L", "150nH", x, y, "+5V_PA", "PA_L",
                                         "LBand_Radar:L_Coilcraft_1812SMS",
                                         fields={"Description": "RF choke, supply side: air core",
                                                 "MPN": "Coilcraft 1812SMS-R15JLC"}),
                        lambda x, y: C("100p", x, y, "+5V_PA"),
                        lambda x, y: C("100n", x, y, "+5V_PA"),
                        lambda x, y: C("10u", x, y, "+5V_PA", fp=C0805),
                        lambda x, y: C("100p", x, y, "PA_OUT", "LPF_IN")])
    s.add("RF_Filter:LFCN-2500", "FL1", "LFCN-2500+", 342.9, 180.34, 0)
    s.nets("FL1", {"1": "LPF_IN", "2": "GND", "3": "TX_RF"})
    s.add("Connector:Conn_Coaxial", "J1", "TX_OUT", 370.84, 180.34, 0, SMA)
    s.nets("J1", {"1": "TX_RF", "2": "GND"})

    s.text("LO: OUTB (diff) -> balun T2 -> pi pad -> LO OUT (to RX board J2, ADL5380 wants ~0 dBm)", 250, 228)
    row(254.0, 243.84, [lambda x, y: R("0", x, y, "LO_A", "LO_RF",
                                       fields={"Description": "Pi pad series arm (3 dB: 17.6R, 6 dB: 37.4R)"}),
                        lambda x, y: R("DNP", x, y, "LO_A", "GND", dnp=True, fields={"Description": "Pi pad shunt"}),
                        lambda x, y: R("DNP", x, y, "LO_RF", "GND", dnp=True, fields={"Description": "Pi pad shunt"})])
    s.add("Connector:Conn_Coaxial", "J2", "LO_OUT", 289.56, 243.84, 0, SMA)
    s.nets("J2", {"1": "LO_RF", "2": "GND"})

    # ============================ RED PITAYA I/O =============================
    s.text("RED PITAYA E1 / E2 (pass-through stacking sockets, long tails)", 20, 200)
    s.add("Connector_Generic:Conn_02x13_Odd_Even", "J8", "RP_E1", 38.1, 233.68, 0,
          "Connector_PinSocket_2.54mm:PinSocket_2x13_P2.54mm_Vertical",
          fields={"Description": "Red Pitaya E1, pass-through stacking socket; pin 5 DIO1_P = PA_EN, pin 6 DIO1_N = LMX_CE"})
    s.nets("J8", {"5": "PA_EN_RP", "6": "LMX_CE", "25": "GND", "26": "GND"})
    for n in range(1, 25):
        if n not in (5, 6):
            s.nc("J8", str(n))
    s.add("Connector_Generic:Conn_02x13_Odd_Even", "J9", "RP_E2", 104.14, 233.68, 0,
          "Connector_PinSocket_2.54mm:PinSocket_2x13_P2.54mm_Vertical",
          fields={"Description": "Red Pitaya E2, pass-through stacking socket; SPI pins 3-6. Pin 21 left open (GND on Gen 1, NC on Gen 2)"})
    s.nets("J9", {"3": "SPI_MOSI", "4": "SPI_MISO", "5": "SPI_SCK", "6": "SPI_CS",
                  "12": "GND", "22": "GND", "25": "GND", "26": "GND"})
    for n in range(1, 25):
        if n not in (3, 4, 5, 6, 12, 22):
            s.nc("J9", str(n))
    row(137.16, 233.68, [lambda x, y: R("1k", x, y, "PA_EN_RP", "PA_EN"),
                         lambda x, y: R("100k", x, y, "PA_EN", "GND",
                                        fields={"Description": "PA off when the GPIO is floating / not configured"}),
                         lambda x, y: R("10k", x, y, "+3V3_DIG", "LMX_CE",
                                        fields={"Description": "LMX enabled unless DIO1_N drives low"}),
                         lambda x, y: R("100", x, y, "MUXOUT", "SPI_MISO",
                                        fields={"Description": "MUXout readback -> MISO (series R at the source)"}),
                         lambda x, y: R("33", x, y, "SPI_SCK", "LMX_SCK",
                                        fields={"Description": "SPI series damping at the E2 entry"}),
                         lambda x, y: R("33", x, y, "SPI_MOSI", "LMX_SDI",
                                        fields={"Description": "SPI series damping at the E2 entry"}),
                         lambda x, y: R("33", x, y, "SPI_CS", "LMX_CSB",
                                        fields={"Description": "SPI series damping at the E2 entry"})])
    s.text("SPI: E2 3 MOSI -> SDI, 4 MISO <- MUXout, 5 SCK, 6 CS -> CSB (3.3 V)", 125, 262, 1.27)

    # mounting holes, power flags
    for i in range(4):
        h = f"H{i + 1}"
        s.add("Mechanical:MountingHole_Pad", h, "M3", 190.5 + i * 12.7, 271.78, 0,
              "LBand_Radar:MountingHole_3.2mm_M3_Pad5.0")
        s.net(h, "1", "GND")
    for i, n in enumerate(["VIN12", "VIN_3V3", "VIN_PA", "+3V3_VCO", "+3V3_DIG",
                           "+3V3_RF", "+3V3_XO", "GND"]):
        s.flag(335.28 + (i % 4) * 10.16, 200.66 + (i // 4) * 17.78, n)
    return s


if __name__ == "__main__":
    OUT.parent.mkdir(exist_ok=True)
    sch = build()
    sch.write(OUT)
    EXPECTED.write_text(json.dumps(sch.expected_nets(), indent=1), encoding="utf-8")
    print(f"wrote {OUT}\nwrote {EXPECTED}")
