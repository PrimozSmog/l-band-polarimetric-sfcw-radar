"""Generate POWER_board/POWER_board.kicad_sch (KiCad 10) from the netlist described below.

    python tools/gen_power_schematic.py   # writes the schematic + expected_nets.json

Reuses the schematic builder of gen_rx_schematic.py (wire stub + net label per pin);
tools/check_netlist.py compares KiCad's netlist with POWER_board/expected_nets.json.

NOTE: this regenerates the whole sheet and gives every symbol a new UUID, so it
breaks the link to an existing PCB. Once the PCB exists, edit the .kicad_sch.

Design (decided 2026-11-26, see PROGRESS.md):
  12 V in: 5.5/2.1 barrel jack J1 (PJ-002AH, as RX J5; pokes through a notch in the TX board) || low-profile terminal J2
  -> F1 4 A PTC (resettable) -> Q1 P-MOSFET reverse protection -> D2 TVS 15 V + bulk -> +12V bus
  +12V -> J7 (private stack header, up to the TX and RX boards)
  +12V -> LMR33630B 5.1 V / 3 A (EN UVLO ~9.4 V) -> F2 2.5 A PTC + D3 TVS 5 V -> Red Pitaya E2 pin 1
  Window cut-out over the Red Pitaya heatsink (PCB only); no parts on the underside except E1/E2.
"""
import json
from pathlib import Path

import gen_rx_schematic as g
from gen_rx_schematic import Sch, Sym

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "POWER_board" / "POWER_board.kicad_sch"
EXPECTED = ROOT / "POWER_board" / "expected_nets.json"
g.PROJECT = "POWER_board"

C0402, C0603, C0805, R0402 = g.C0402, g.C0603, g.C0805, g.R0402
C1210 = "Capacitor_SMD:C_1210_3225Metric"
LED0603 = "LED_SMD:LED_0603_1608Metric"
SOCK_2x13 = "Connector_PinSocket_2.54mm:PinSocket_2x13_P2.54mm_Vertical"


class PwrSch(Sch):
    def write(self, path):
        doc = [Sym("kicad_sch"), [Sym("version"), Sym("20260101")], [Sym("generator"), "eeschema"],
               [Sym("generator_version"), "10.0"], [Sym("uuid"), self.root_uuid],
               [Sym("paper"), "A3"],
               [Sym("title_block"), [Sym("title"), "L-Band SFCW Radar - Power Board"],
                [Sym("date"), "2026-11-26"], [Sym("rev"), "0.1"],
                [Sym("company"), "FERI, University of Maribor"],
                [Sym("comment"), 1, "12 V in -> Red Pitaya 5 V / 3 A (E2 pin 1) + 12 V up the stack (J7)"],
                [Sym("comment"), 2, "Do not power the Red Pitaya from its own USB supply at the same time"],
                [Sym("comment"), 3, "Author: Primoz Smogavec"]],
               [Sym("lib_symbols")] + list(self.lib_symbols.values())]
        doc += self.items
        doc += [[Sym("sheet_instances"), [Sym("path"), "/", [Sym("page"), "1"]]],
                [Sym("embedded_fonts"), Sym("no")]]
        path.write_text(g.ser(doc) + "\n", encoding="utf-8")


def build():
    s = PwrSch()
    count = {}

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

    def row(x0, y, parts=(), dx=7.62):
        for i, f in enumerate(parts):
            f(x0 + i * dx, y)

    # ======================= 12 V INPUT + PROTECTION =========================
    s.text("12 V INPUT: jack || terminal -> 4 A PTC -> reverse protection -> TVS", 15, 18)
    s.add("Connector:Barrel_Jack_Switch", "J1", "DC 12V", 20.32, 40.64, 0,
          "Connector_BarrelJack:BarrelJack_Horizontal",
          fields={"Description": "DC jack 5.5 x 2.1 mm (2.0 mm pin), 5 A, centre positive; same part as RX J5",
                  "MPN": "Same Sky PJ-002AH"})
    s.nets("J1", {"1": "+12V_IN", "2": "GND", "3": "GND"})
    s.add("Connector:Screw_Terminal_01x02", "J2", "12V IN", 20.32, 60.96, 180,
          "TerminalBlock_Phoenix:TerminalBlock_Phoenix_PTSM-0,5-2-2.5-H-THR_1x02_P2.50mm_Horizontal",
          fields={"Description": "Low-profile push-in terminal (~5 mm high, 6 A, 0.14-0.5 mm2), in parallel with J1 (pin 1 = +12 V)",
                  "MPN": "Phoenix Contact 1770885 (PTSM 0,5/2-2,5-H THR R24)"})
    s.nets("J2", {"1": "+12V_IN", "2": "GND"})
    count["F"] = 0
    two("Device:Polyfuse", "F", "4A hold", 50.8, 40.64, "+12V_IN", "F_OUT", "Fuse:Fuse_2920_7451Metric",
        fields={"Description": "Main resettable fuse, 4 A hold / 8 A trip, 16 V", "MPN": "Bourns MF-LSMF400/16X-2"})
    s.add("Transistor_FET:SUD19P06-60", "Q1", "DMP4015SK3", 73.66, 38.1, 0, "Package_TO_SOT_SMD:TO-252-2",
          fields={"Description": "Reverse-polarity protection, P-MOSFET -40 V, 11 mOhm",
                  "MPN": "Diodes DMP4015SK3-13"})
    s.nets("Q1", {"2": "F_OUT", "3": "+12V", "1": "Q1_G"})
    count["D"] = 0
    two("Device:D_Zener", "D", "12V", 93.98, 45.72, "+12V", "Q1_G", "Diode_SMD:D_SOD-123",
        fields={"Description": "Gate clamp, keeps |Vgs| < 25 V during transients", "MPN": "BZT52C12"})
    R("10k", 109.22, 45.72, "Q1_G", "GND")
    two("Device:D_TVS", "D", "SMBJ15A", 124.46, 45.72, "+12V", "GND", "Diode_SMD:D_SMB",
        fields={"Description": "TVS 15 V stand-off, 24.4 V clamp (unidirectional, cathode = pin 1 to +12V)",
                "MPN": "Littelfuse SMBJ15A"})
    two("Device:C_Polarized", "C", "47u/35V", 139.7, 45.72, "+12V", "GND", "Capacitor_SMD:CP_Elec_6.3x7.7",
        fields={"Description": "Bulk / hot-plug damping, aluminium electrolytic, 7.7 mm high (fits under the TX board)",
                "MPN": "Panasonic EEE-FK1V470P"})
    s.text("Reverse polarity: Q1 Vgs > 0 -> off, body diode blocks. 15 V max input (TVS clamps above ~17 V -> F1 trips, resets when cool).", 15, 72, 1.27)

    # ============================= 12 V OUT ===================================
    s.add("Connector_Generic:Conn_01x04", "J7", "12V_STACK", 25.4, 99.06, 180,
          "Connector_PinSocket_2.54mm:PinSocket_1x04_P2.54mm_Vertical",
          fields={"Description": "Private 12 V stack socket, underside, tails up into the TX board's J7 (Samtec ESQ-104-13-G-S)",
                  "MPN": "Samtec ESQ-104-13-G-S"})
    s.nets("J7", {"1": "+12V", "2": "+12V", "3": "GND", "4": "GND"})
    row(50.8, 99.06, dx=15.24, parts= [lambda x, y: R("4.7k", x, y, "+12V", "LED_12V"),
                      lambda x, y: two("Device:LED", "D", "GRN", x, y, "GND", "LED_12V", LED0603,
                                       fields={"Description": "12 V present"})])
    s.text("12 V to TX + RX (each has its own 0.5 A PTC)", 15, 86, 1.27)

    # ========================= 5 V / 3 A BUCK =================================
    s.text("RED PITAYA 5 V: LMR33630B 1.4 MHz, 5.1 V / 3 A -> 2.5 A PTC -> E2 pin 1", 170, 18)
    row(172.72, 40.64, [lambda x, y: C("10u/25V", x, y, "+12V", fp=C1210),
                       lambda x, y: C("10u/25V", x, y, "+12V", fp=C1210),
                       lambda x, y: C("220n", x, y, "+12V"),
                       lambda x, y: R("100k", x, y, "+12V", "BUCK_EN"),
                       lambda x, y: R("15k", x, y, "BUCK_EN", "GND")])
    s.add("Regulator_Switching:LMR33630BDDA", "U1", "LMR33630BDDA", 223.52, 43.18, 0)
    s.nets("U1", {"2": "+12V", "3": "BUCK_EN", "1": "GND", "6": "BUCK_VCC",
                  "7": "BUCK_BOOT", "5": "BUCK_FB", "8": "BUCK_SW"})
    s.nc("U1", "4")
    row(246.38, 40.64, [lambda x, y: C("1u", x, y, "BUCK_VCC", fp=C0603),
                        lambda x, y: C("100n", x, y, "BUCK_BOOT", "BUCK_SW"),
                        lambda x, y: two("Device:L", "L", "3.3uH", x, y, "BUCK_SW", "+5V_BUCK",
                                         "Inductor_SMD:L_Coilcraft_XAL6030-XXX",
                                         fields={"Description": "Buck inductor, shielded, Isat 8 A",
                                                 "MPN": "Coilcraft XAL6030-332MEC"}),
                        lambda x, y: R("100k", x, y, "+5V_BUCK", "BUCK_FB"),
                        lambda x, y: R("24.3k", x, y, "BUCK_FB", "GND")])
    row(289.56, 40.64, [lambda x, y: C("22u/16V", x, y, "+5V_BUCK", fp=C1210),
                        lambda x, y: C("22u/16V", x, y, "+5V_BUCK", fp=C1210),
                        lambda x, y: C("22u/16V", x, y, "+5V_BUCK", fp=C1210),
                        lambda x, y: C("22u/16V", x, y, "+5V_BUCK", fp=C1210),
                        lambda x, y: C("100n", x, y, "+5V_BUCK")])
    s.text("VOUT = 1 V x (1 + 100k/24.3k) = 5.12 V (PTC + connector drop -> ~5.0 V at the Red Pitaya)", 170, 62, 1.27)
    s.text("UVLO: 1.231 V x (1 + 100k/15k) = 9.4 V on, ~8.7 V off.  Ripple (12-5.1)x0.43/(1.4 MHz x 3.3 uH) = 0.64 A", 170, 66, 1.27)

    # ======================= 5 V OUT to Red Pitaya ============================
    s.text("5 V to the Red Pitaya (E2 pin 1): PTC trips on overload or if the TVS clamps a buck fault", 170, 86, 1.27)
    two("Device:Polyfuse", "F", "2.5A hold", 177.8, 99.06, "+5V_BUCK", "+5V_RP", "Fuse:Fuse_1812_4532Metric",
        fields={"Description": "Red Pitaya 5 V feed, 2.5 A hold, 16 V", "MPN": "Bourns MF-MSMF250/16X-2"})
    row(195.58, 99.06, dx=15.24, parts=[lambda x, y: two("Device:D_TVS", "D", "SMAJ6.0A", x, y, "+5V_RP", "GND", "Diode_SMD:D_SMA",
                                         fields={"Description": "TVS 6 V stand-off (rail is 5.12 V), 10.3 V clamp: buck fault -> PTC trips (cathode = pin 1 to +5V_RP)",
                                                 "MPN": "Littelfuse SMAJ6.0A"}),
                        lambda x, y: C("10u", x, y, "+5V_RP", fp=C0805),
                        lambda x, y: R("1k", x, y, "+5V_RP", "LED_5V"),
                        lambda x, y: two("Device:LED", "D", "GRN", x, y, "GND", "LED_5V", LED0603,
                                         fields={"Description": "Red Pitaya 5 V present"})])

    # ===================== RED PITAYA E1 / E2 (pass-through) ==================
    s.text("RED PITAYA E1 / E2 (pass-through stacking sockets on the underside, long tails up)", 15, 135)
    s.add("Connector_Generic:Conn_02x13_Odd_Even", "J8", "RP_E1", 38.1, 175.26, 0, SOCK_2x13,
          fields={"Description": "Red Pitaya E1, pass-through stacking socket (only GND used here)"})
    s.nets("J8", {"25": "GND", "26": "GND"})
    for n in range(1, 25):
        s.nc("J8", str(n))
    s.add("Connector_Generic:Conn_02x13_Odd_Even", "J9", "RP_E2", 104.14, 175.26, 0, SOCK_2x13,
          fields={"Description": "Red Pitaya E2, pass-through stacking socket; pin 1 = +5 V into the Red Pitaya. "
                                 "Pin 21 left open (GND on Gen 1, NC on Gen 2)"})
    s.nets("J9", {"1": "+5V_RP", "12": "GND", "22": "GND", "25": "GND", "26": "GND"})
    for n in range(2, 25):
        if n not in (12, 22):
            s.nc("J9", str(n))

    # mounting holes, power flags
    for i in range(4):
        h = f"H{i + 1}"
        s.add("Mechanical:MountingHole_Pad", h, "M3", 200.66 + i * 12.7, 180.34, 0,
              "LBand_Radar:MountingHole_3.2mm_M3_Pad5.0")
        s.net(h, "1", "GND")
    for i, n in enumerate(["+12V_IN", "+12V", "GND"]):
        s.flag(200.66 + i * 12.7, 152.4, n)
    return s


if __name__ == "__main__":
    OUT.parent.mkdir(exist_ok=True)
    sch = build()
    sch.write(OUT)
    EXPECTED.write_text(json.dumps(sch.expected_nets(), indent=1), encoding="utf-8")
    print(f"wrote {OUT}\nwrote {EXPECTED}")
