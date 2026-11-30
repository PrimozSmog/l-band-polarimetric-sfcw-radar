"""Generate RX_board/RX_board.kicad_sch: dual-channel RX board of the polarimetric radar (KiCad 10).

    python tools/gen_symbols_pol.py      # library first
    python tools/gen_rxp_schematic.py    # writes the sheet + RX_board/expected_nets.json

Wired inside each block; labels only for nets that leave a block (rails, LO_x, CAL_x).
Every wire call registers its net, so the KiCad netlist can be compared with the intent:
    python tools/gen_rxp_schematic.py --check
Design: ARCHITECTURE.md + DETAILED_DESIGN.md sections 1-5.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import gen_rx_schematic as g      # noqa: E402
from gen_rx_schematic import Sym  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "RX_board" / "RX_board.kicad_sch"
EXPECTED = ROOT / "RX_board" / "expected_nets.json"
g.PROJECT = "RX_board"

C0402, C0603, C0805, R0402, L0603, SMA = g.C0402, g.C0603, g.C0805, g.R0402, g.L0603, g.SMA
C1210 = "Capacitor_SMD:C_1210_3225Metric"
L0402 = "Inductor_SMD:L_0402_1005Metric"
L0805 = "Inductor_SMD:L_0805_2012Metric"


class RxSch(g.Sch):
    def write(self, path):
        doc = [Sym("kicad_sch"), [Sym("version"), Sym("20260101")], [Sym("generator"), "eeschema"],
               [Sym("generator_version"), "10.0"], [Sym("uuid"), self.root_uuid],
               [Sym("paper"), "A2"],
               [Sym("title_block"), [Sym("title"), "L-Band Polarimetric SFCW Radar - Dual RX Board"],
                [Sym("date"), "2026-11-30"], [Sym("rev"), "0.1"],
                [Sym("company"), "FERI, University of Maribor"],
                [Sym("comment"), 1, "Two RX channels (H, V): LNA + ADL5380 + 90 deg IF network (5 MHz) + AD8130 + 15 MHz LPF"],
                [Sym("comment"), 2, "LO = synth f (TX board) -> TRF370417 SSB modulator driven by Red Pitaya DACs -> f + 5 MHz"],
                [Sym("comment"), 3, "Author: Primoz Smogavec"]],
               [Sym("lib_symbols")] + list(self.lib_symbols.values())]
        doc += self.items
        doc += [[Sym("sheet_instances"), [Sym("path"), "/", [Sym("page"), "1"]]],
                [Sym("embedded_fonts"), Sym("no")]]
        path.write_text(g.ser(doc) + "\n", encoding="utf-8")


s = RxSch()
_cnt = {}


RESERVED = {"J7", "J8", "J9"}      # stack sockets: same refs on every board (tools/stack_sockets.py)


def ref(prefix):
    while True:
        _cnt[prefix] = _cnt.get(prefix, 0) + 1
        r = f"{prefix}{_cnt[prefix]}"
        if r not in RESERVED:
            return r


def add(lid, prefix, val, x, y, rot=0, fp=None, **kw):
    r = prefix if prefix in RESERVED else ref(prefix)
    s.add(lid, r, val, x, y, rot, fp, **kw)
    return r


def P(r, n):
    return s.pin_pos(r, n)[0]


def on(net, r, *pins):
    for n in pins:
        s._u(f"{r}.{n}", f"net:{net}")


def W(net, *pts):
    pp = []
    for q in pts:
        if isinstance(q[0], str):
            on(net, q[0], q[1])
            q = P(q[0], q[1])
        pp.append((round(q[0], 3), round(q[1], 3)))
    for a, b in zip(pp, pp[1:]):
        if a != b:
            assert a[0] == b[0] or a[1] == b[1], (net, a, b)
            s.wire(a, b)


def N(r, n, net):
    s.net(r, n, net)


def gd(r, n):
    """GND symbol straight on a pin, pointing down."""
    p = P(r, n)
    s._gnd_count = getattr(s, "_gnd_count", 0) + 1
    s.add("power:GND", f"#PWR{s._gnd_count:03d}", "GND", p[0], p[1], 0)
    on("GND", r, n)


HZ, BELOW, FIELD_AT = [], set(), {}


def hz(lid, prefix, val, xc, y, fp=None, **kw):
    """Two-pin part lying horizontally: pin 1 left (xc - 3.81 for R/C/L)."""
    r = add(lid, prefix, val, xc, y, 90, fp, **kw)
    HZ.append(r)
    return r


def sh(lid, prefix, val, x, yp, net, fp=None, up=False, gnd=True, **kw):
    """Vertical two-pin part hanging from a line at yp (pin on `net`), other end to GND.
    up=False: hangs down (pin 1 on the line); up=True: stands up (pin 2 on the line)."""
    r = add(lid, prefix, val, x, yp - 3.81 if up else yp + 3.81, 0, fp, **kw)
    on(net, r, "2" if up else "1")
    if gnd:
        N(r, "1" if up else "2", "GND")
    return r


def C(val, x, yp, net, fp=C0402, **kw):
    return sh("Device:C", "C", val, x, yp, net, fp, **kw)


def R(val, x, yp, net, fp=R0402, **kw):
    return sh("Device:R", "R", val, x, yp, net, fp, **kw)


def Rh(val, xc, y, **kw):
    return hz("Device:R", "R", val, xc, y, R0402, **kw)


def Ch(val, xc, y, fp=C0402, **kw):
    return hz("Device:C", "C", val, xc, y, fp, **kw)


def coax(name, x, y, rot=180, desc=""):
    r = add("Connector:Conn_Coaxial", "J", name, x, y, rot, SMA, fields={"Description": desc})
    N(r, "2", "GND")
    return r


def text(t, x, y, size=1.27):
    s.text(t, x, y, size)


# =========================================================================== POWER
LEFT = []          # parts whose ref/value go on the left


def gsym(p, d="down"):
    rot = {"down": 0, "up": 180, "right": 90, "left": 270}[d]
    s._gnd_count = getattr(s, "_gnd_count", 0) + 1
    s.add("power:GND", f"#PWR{s._gnd_count:03d}", "GND", p[0], p[1], rot)


text("POWER: 12 V (J7 stack / J5 bench) -> LMR33630B 5.65 V -> 3 x LT3045 5.0 V (LO, RX-H, RX-V); -4.5 V for the AD8130s", 15, 22, 2.0)
yl = 45.72
J7 = add("Connector_Generic:Conn_01x04", "J7", "12V_STACK", 17.78, 48.26, 180,
         "Connector_PinSocket_2.54mm:PinSocket_1x04_P2.54mm_Vertical",
         fields={"Description": "Private 12 V stack header (power board -> TX -> RX); short-tail socket on the underside"})
J5 = add("Connector:Barrel_Jack", "J", "DC 12V", 15.24, 66.04, 0, "Connector_BarrelJack:BarrelJack_Horizontal",
         fields={"Description": "12 V bench input (stand-alone only; in the stack use J7)"})
F1 = hz("Device:Polyfuse", "F", "1.1A hold", 40.64, yl, "Fuse:Fuse_1206_3216Metric",
        fields={"Description": "Resettable fuse, 1.1 A hold, >= 16 V (RX draws ~0.5 A at 12 V)"})
W("+12V_IN", (J7, "2"), (30.48, 48.26), (30.48, yl), (F1, "1"))
W("+12V_IN", (J7, "1"), (30.48, 50.8), (30.48, 48.26))
W("+12V_IN", (J5, "1"), (30.48, 63.5), (30.48, 50.8))
s.label_at((30.48, 57.15), (1, 0), "+12V_IN")
W("GND", (J7, "3"), (25.4, 45.72), (25.4, 43.18), (J7, "4"))
W("GND", (25.4, 43.18), (25.4, 40.64)); gsym((25.4, 40.64), "up")
N(J5, "2", "GND")
D1 = add("Device:D_Schottky", "D", "SS24", 53.34, yl, 180, "Diode_SMD:D_SMA",
         fields={"Description": "Reverse-polarity protection, 2 A 40 V Schottky"})
W("F_OUT", (F1, "2"), (D1, "2"))
U1 = add("Regulator_Switching:LMR33630BDDA", "U", "LMR33630BDDA", 106.68, 50.8, 0)
W("VIN12", (D1, "1"), (U1, "2"))
s.label_at((58.42, yl), (1, 0), "VIN12")

C("10u/25V", 63.5, yl, "VIN12", C1210)
C("220n", 73.66, yl, "VIN12")
W("VIN12", (U1, "3"), (91.44, 50.8), (91.44, yl))
W("BUCK_VCC", (U1, "6"), (86.36, 55.88))
C("1u", 86.36, 55.88, "BUCK_VCC", C0603)
N(U1, "1", "GND"); on("GND", U1, "9")
s.nc(U1, "4")
Cb = add("Device:C", "C", "100n", 121.92, 41.91, 0, C0402)
W("BUCK_BOOT", (U1, "7"), (Cb, "2"))
L1 = hz("Device:L", "L", "3.3uH", 133.35, 48.26, "Inductor_SMD:L_Coilcraft_XAL6030-XXX",
        fields={"Description": "Buck inductor, shielded", "MPN": "Coilcraft XAL6030-332MEC"})
W("BUCK_SW", (Cb, "1"), (127.0, 38.1), (127.0, 48.26))
W("BUCK_SW", (U1, "8"), (127.0, 48.26), (L1, "1"))
Rf1 = R("100k", 144.78, 48.26, "BUCK_OUT", gnd=False)
Rf2 = R("21.5k", 144.78, 55.88, "BUCK_FB")
W("BUCK_FB", (U1, "5"), (139.7, 53.34), (139.7, 55.88), (Rf1, "2"))
for x in (154.94, 165.1):
    C("22u/16V", x, 48.26, "BUCK_OUT", C1210)
text("VOUT = 1 V x (1 + 100k/21.5k) = 5.65 V, 1.4 MHz", 95, 88)

LDO = [("LO", "+5V_LO", True), ("RXH", "+5V_RXH", False), ("RXV", "+5V_RXV", False)]
XL = [185.42 + i * 88.9 for i in range(3)]
W("BUCK_OUT", (L1, "2"), (172.72, 48.26), (172.72, 35.56), (XL[2], 35.56))
s.label_at((147.32, 48.26), (1, 0), "BUCK_OUT")
for i, (tag, out, led) in enumerate(LDO):
    x0 = XL[i]
    vin, set_, pg = f"VIN_{tag}", f"SET_{tag}", f"PGFB_{tag}"
    fb = add("Device:FerriteBead_Small", "FB", "BLM18PG221SN1", x0 + 2.54, 48.26, 90, L0603, hide_value=True)
    W("BUCK_OUT", (x0, 35.56), (fb, "1"))
    U = add("Regulator_Linear:LT3045xMSE", "U", "LT3045EMSE", x0 + 40.64, 50.8, 0)
    W(vin, (fb, "2"), (U, "1")); on(vin, U, "2", "3")
    s.label_at((x0 + 7.62, 48.26), (1, 0), vin)
    LEFT.append(C("10u/25V", x0 + 10.16, 48.26, vin, C0805))
    LEFT.append(C("100n", x0 + 20.32, 48.26, vin))
    W(vin, (U, "4"), (x0 + 27.94, 50.8), (x0 + 27.94, 48.26))
    W("GND", (U, "6"), (x0 + 25.4, 53.34), (x0 + 25.4, 58.42)); gsym((x0 + 25.4, 58.42))
    W(set_, (U, "8"), (x0 + 27.94, 55.88), (x0 + 27.94, 66.04), (x0 + 5.08, 66.04))
    LEFT.append(R("49.9k 0.1%", x0 + 20.32, 66.04, set_))
    LEFT.append(C("4.7u", x0 + 5.08, 66.04, set_, C0603))
    N(U, "9", "GND"); on("GND", U, "13")
    W(out, (U, "11"), (x0 + 83.82, 48.26), (x0 + 83.82, 53.34)); on(out, U, "12")
    W(out, (U, "10"), (x0 + 53.34, 50.8), (x0 + 53.34, 48.26))
    ra = R("143k", x0 + 60.96, 48.26, out, gnd=False)
    R("10k", x0 + 60.96, 55.88, pg)
    W(pg, (U, "7"), (x0 + 55.88, 53.34), (x0 + 55.88, 55.88), (ra, "2"))
    s.nc(U, "5")
    C("10u", x0 + 71.12, 48.26, out, C0805)
    s.label_at((x0 + 83.82, 53.34), (0, 1), out)
    text(f"{out}: 100 uA x 49.9k = 4.99 V", x0 + 2, 88)

# -4.5 V
xc = 454.66
fbc = add("Device:FerriteBead_Small", "FB", "BLM18PG221SN1", xc + 2.54, yl, 90, L0603, hide_value=True)
N(fbc, "1", "+5V_RXH")
Ucp = add("Regulator_SwitchedCapacitor:TPS60403DBV", "U", "TPS60403DBV", xc + 25.4, 50.8, 0)
W("VIN_CP", (fbc, "2"), (Ucp, "2"))
s.label_at((xc + 5.08, yl), (1, 0), "VIN_CP")
C("1u", xc + 10.16, yl, "VIN_CP", C0603)
Cfly = add("Device:C", "C", "1u", xc + 43.18, 53.34, 0, C0603)
W("CP_FLYP", (Ucp, "5"), (xc + 40.64, 50.8), (xc + 40.64, 49.53), (Cfly, "1"))
W("CP_FLYN", (Ucp, "3"), (xc + 40.64, 55.88), (xc + 40.64, 57.15), (Cfly, "2"))
N(Ucp, "4", "GND")
Uneg = add("Regulator_Linear:TPS7A3301RGW", "U", "TPS7A3301RGW", xc + 78.74, 50.8, 0)
W("-5V_CP", (Ucp, "1"), (Uneg, "15")); on("-5V_CP", Uneg, "16")
C("2.2u", xc + 50.8, yl, "-5V_CP", C0603)
W("-5V_CP", (Uneg, "13"), (xc + 66.04, 48.26), (xc + 66.04, yl))
W("NEG_NR", (Uneg, "14"), (xc + 60.96, 53.34))
C("10n", xc + 60.96, 53.34, "NEG_NR")
N(Uneg, "7", "GND"); N(Uneg, "21", "GND")
W("-4V5", (Uneg, "1"), (xc + 124.46, yl), (xc + 124.46, 50.8)); on("-4V5", Uneg, "20")
rn1 = R("28.0k", xc + 93.98, yl, "-4V5", gnd=False)
cff = C("10n", xc + 104.14, yl, "-4V5", gnd=False)
R("10.0k", xc + 93.98, 53.34, "NEG_FB")
W("NEG_FB", (Uneg, "3"), (rn1, "2"), (cff, "2"))
C("10u", xc + 114.3, yl, "-4V5", C0805)
s.label_at((xc + 124.46, 50.8), (0, 1), "-4V5")
text("-4.5 V: TPS60403 (-5 V) -> TPS7A3301", xc, 88)
text("VOUT = -1.176 V x (1 + 28k/10k) = -4.47 V (AD8130 VS-, ~25 mA)", xc, 92)

# =========================================================================== LO GENERATION
text("LO GENERATION: Red Pitaya DACs (cos / sin 5 MHz) -> THS4521 x 2 (SE -> diff, VOCM 1.7 V) -> TRF370417 SSB modulator; "
     "LO IN (f, from TX board) -> LO = f + 5 MHz -> PSA4-5043+ -> 3 dB pad -> GP2S1+ -> baluns -> ADL5380 LO (H, V)", 15, 98, 2.0)
DX = 15.24


def dac_driver(tag, name, yy):
    """Red Pitaya DAC (50R terminated) -> THS4521, gain 0.604, outputs -> 49.9R + 150p -> TRF baseband."""
    j = add("Connector:Conn_Coaxial", "J", name, 15.24, yy - 5.08, 180, SMA,
            fields={"Description": f"Red Pitaya {'OUT1' if tag == 'I' else 'OUT2'} ({'cos' if tag == 'I' else 'sin'} 5 MHz, DC coupled)"})
    N(j, "2", "GND")
    u = add("Amplifier_Difference:THS4521IDGK", "U", "THS4521IDGK", 91.44, yy, 0,
            fields={"Description": "FDA: DAC single-ended -> TRF370417 differential baseband, VOCM 1.7 V"})
    R("49.9", 27.94, yy - 5.08, f"{tag}_DAC", up=True,
      fields={"Description": "Red Pitaya output termination (outputs are specified into 50R)"})
    rgp = Rh("1k", 45.72, yy - 5.08)
    W(f"{tag}_DAC", (j, "1"), (rgp, "1"))
    W(f"{tag}_INP", (rgp, "2"), (u, "8"))
    rgn = Rh("1k", 66.04, yy + 5.08)
    N(rgn, "1", "GND")
    W(f"{tag}_INN", (rgn, "2"), (u, "1"))
    rfp = Rh("604", 85.09, yy - 25.4, fields={"Description": "RF (VOUT- -> VIN+), gain RF/RG = 0.604"})
    rfn = Rh("604", 91.44, yy + 15.24, fields={"Description": "RF (VOUT+ -> VIN-)"})
    W(f"{tag}_INP", (58.42, yy - 5.08), (58.42, yy - 25.4), (rfp, "1"))
    W(f"{tag}_INN", (73.66, yy + 5.08), (73.66, yy + 15.24), (rfn, "1"))
    W(f"{tag}_VOCM", (u, "2"), (20.32, yy + 2.54))
    LEFT.append(R("1k", 20.32, yy + 2.54, f"{tag}_VOCM"))
    C("1u", 30.48, yy + 2.54, f"{tag}_VOCM", C0603)
    rtop = R("1.87k", 40.64, yy + 2.54, f"{tag}_VOCM", gnd=False)
    N(rtop, "2", "+5V_LO")
    N(u, "7", "+5V_LO")
    W("+5V_LO", (u, "3"), (88.9, yy - 10.16), (99.06, yy - 10.16))
    s.label_at((99.06, yy - 10.16), (1, 0), "+5V_LO")
    LEFT.append(C("100n", 93.98, yy - 10.16, "+5V_LO", up=True))
    N(u, "6", "GND")
    rom = Rh("49.9", 119.38, yy - 2.54)
    rop = Rh("49.9", 119.38, yy + 2.54)
    BELOW.add(rop)
    W(f"{tag}_OM", (u, "5"), (111.76, yy - 2.54), (rom, "1"))
    W(f"{tag}_OM", (111.76, yy - 2.54), (111.76, yy - 25.4), (rfp, "2"))
    W(f"{tag}_OP", (u, "4"), (109.22, yy + 2.54), (rop, "1"))
    W(f"{tag}_OP", (109.22, yy + 2.54), (109.22, yy + 15.24), (rfn, "2"))
    C("150p", 129.54, yy - 2.54, f"BB{tag}_M", up=True)
    C("150p", 129.54, yy + 2.54, f"BB{tag}_P")
    return rom, rop


yI, yQ = 132.08, 180.34
romI, ropI = dac_driver("I", "DAC_I", yI)
romQ, ropQ = dac_driver("Q", "DAC_Q", yQ)
T = add("LBand_Radar:TRF370417", "U", "TRF370417", 162.56, 152.4, 0,
        fields={"Description": "SSB modulator: LO f -> f + 5 MHz (DAC phase sets the IF phase)"})
FIELD_AT[T] = (167.64, 170.18)
W("BBI_M", (romI, "2"), (139.7, yI - 2.54), (139.7, 142.24), (T, "21"))
W("BBI_P", (ropI, "2"), (137.16, yI + 2.54), (137.16, 144.78), (T, "22"))
# Q pair crossed here (layout, 2026-11-30): THS4521 VOUT- -> BBQN, VOUT+ -> BBQP. Inverts Q: the software
# flips the sin sign (same knob as the sideband choice). The two wires cross without a junction.
W("BBQ_M", (romQ, "2"), (139.7, yQ - 2.54), (139.7, 152.4), (T, "9"))
W("BBQ_P", (ropQ, "2"), (142.24, yQ + 2.54), (142.24, 149.86), (T, "10"))
W("+5V_LO", (T, "24"), (160.02, 134.62), (203.2, 134.62)); W("+5V_LO", (T, "18"), (165.1, 134.62))
s.label_at((203.2, 134.62), (1, 0), "+5V_LO")
C("10p", 170.18, 134.62, "+5V_LO", up=True)
C("1n", 180.34, 134.62, "+5V_LO", up=True)
C("4.7u", 190.5, 134.62, "+5V_LO", C0603, up=True)
N(T, "25", "GND"); on("GND", T, "2", "5", "8", "11", "12", "14", "17", "19", "20", "23")
ylo = 208.28
jlo = coax("LO_IN", 104.14, ylo, desc="LO from TX board (synth OUTB, f, 0.5-2.5 GHz)")
rlos = Rh("0", 127.0, ylo, fields={"Description": "LO pi pad series (3 dB: 17.8R)"})
W("LO_J", (jlo, "1"), (rlos, "1"))
R("292", 119.38, ylo, "LO_J", dnp=True, fields={"Description": "LO pi pad shunt (3 dB: 294R)"})
clop = Ch("100p", 139.7, ylo)
W("LO_PAD", (rlos, "2"), (clop, "1"))
R("292", 133.35, ylo, "LO_PAD", dnp=True, fields={"Description": "LO pi pad shunt"})
W("TRF_LOP", (clop, "2"), (144.78, ylo), (144.78, 157.48), (T, "3"))
W("TRF_LON", (T, "4"), (147.32, 160.02))
clon = add("Device:C", "C", "100p", 147.32, 163.83, 0, C0402)
on("TRF_LON", clon, "1")
rlon = add("Device:R", "R", "49.9", 147.32, 171.45, 0, R0402, fields={"Description": "LON termination"})
on("TRF_LON_T", clon, "2"); on("TRF_LON_T", rlon, "1")
N(rlon, "2", "GND")
yo = 152.4
crfo = Ch("100p", 180.34, yo)
W("TRF_OUT", (T, "16"), (crfo, "1"))
rp1 = Rh("0", 195.58, yo, fields={"Description": "Pad series (0R; fit a pad if the LO amp needs backing off)"})
W("LOA_PAD", (crfo, "2"), (rp1, "1"))
R("DNP", 187.96, yo, "LOA_PAD", dnp=True)
clai = Ch("100p", 210.82, yo)
W("LOA_PAD2", (rp1, "2"), (clai, "1"))
R("DNP", 203.2, yo, "LOA_PAD2", dnp=True)
ula = add("LBand_Radar:PSA4-5043+", "U", "PSA4-5043+", 226.06, yo, 0,
          fields={"Description": "LO amplifier (same part as the LNAs)"})
W("LOA_IN", (clai, "2"), (ula, "3"))
N(ula, "2", "GND"); on("GND", ula, "4")
lb1 = add("Device:L", "L", "33nH", 236.22, 144.78, 0, L0402,
          fields={"Description": "RF choke, RF side (as LNA bias)", "MPN": "Coilcraft 0402HP-33NXJLU"})
LEFT.append(lb1)
lb2 = hz("Device:L", "L", "150nH", 240.03, 140.97, "LBand_Radar:L_Coilcraft_1812SMS",
         fields={"Description": "RF choke, supply side", "MPN": "Coilcraft 1812SMS-R15JLC"})
on("LOA_L", lb1, "1"); on("LOA_L", lb2, "1")
clao = Ch("100p", 242.57, yo)
W("LOA_OUT", (ula, "1"), (236.22, yo), (clao, "1"))
W("LOA_OUT", (236.22, yo), (lb1, "2"))
rb = Rh("0", 271.78, 140.97)
W("LOA_VD", (lb2, "2"), (rb, "1"))
C("100p", 248.92, 140.97, "LOA_VD", up=True)
C("100n", 259.08, 140.97, "LOA_VD", up=True)
N(rb, "2", "+5V_LO")
rp2 = Rh("17.8", 260.35, yo, fields={"Description": "3 dB pad series (sets the LO level with the DAC table)"})
W("LOA_C", (clao, "2"), (rp2, "1"))
R("294", 250.19, yo, "LOA_C", fields={"Description": "3 dB pad shunt"})
ps = add("LBand_Radar:GP2S1+", "PS", "GP2S1+", 284.48, yo, 0,
         fields={"Description": "LO splitter to RX-H / RX-V (matched paths)"})
W("LO_SPL", (rp2, "2"), (ps, "2"))
R("294", 269.24, yo, "LO_SPL", fields={"Description": "3 dB pad shunt"})
N(ps, "13", "GND"); on("GND", ps, "1", "3", "4", "5", "6", "8", "10", "11", "12")


def lo_balun(ch, port, yb, xw):
    c1 = Ch("100p", 302.26, yb)
    W(f"LO_{ch}_SPL", (ps, port), (xw, P(ps, port)[1]), (xw, yb), (c1, "1"))
    t = add("LBand_Radar:TCM1-63AX+", "T", "TCM1-63AX+", 317.5, yb + 2.54, 0)
    W(f"LO_{ch}_PRI", (c1, "2"), (t, "3"))
    gd(t, "2"); s.nc(t, "1"); s.nc(t, "5")
    cp = Ch("100p", 330.2, yb); cn = Ch("100p", 330.2, yb + 5.08)
    BELOW.add(cn)
    W(f"LO_{ch}_SP", (t, "6"), (cp, "1")); W(f"LO_{ch}_SN", (t, "4"), (cn, "1"))
    # balun outputs swapped at the ADL5380 (layout, 2026-11-30): LO phase +180 deg, same on H and V
    N(cp, "2", f"LO_{ch}_N"); N(cn, "2", f"LO_{ch}_P")


lo_balun("H", "9", 137.16, 297.18)   # splitter ports swapped for layout (2026-11-30): pin 9 -> RX-H
lo_balun("V", "7", 167.64, 294.64)   # (the two wires cross without a junction)
text("THS4521: G = 604/1k; VOCM = 5 V x 0.96k/2.83k = 1.69 V; 49.9R + 150p per output (21 MHz). DAC amplitude per step = LO levelling table.", 165, 190, 1.27)
text("If the IF network selects the wrong sideband: put the LO at f - 5 MHz (flip the DAC sin sign). No hardware change.", 165, 194, 1.27)

# =========================================================================== CAL IN
text("CAL IN (loopback from TX board, always on) -> cal switch (CAL_EN) -> GP2S1+ -> CAL_H / CAL_V", 345, 115, 1.5)
text("(each: 49.9R termination + 1k tap right at the LNA input). CAL_EN low = RF2 (50R) = cal off (PE42520 LS = 0)", 345, 119, 1.5)
jcal = coax("CAL_IN", 358.14, 152.4, desc="Loopback from TX board CAL OUT (always on, about -4.5 dBm)")
usw = add("LBand_Radar:PE42520", "U", "PE42520C-Z", 386.08, 152.4, 0,
          fields={"Description": "Cal switch, absorptive, LS = 0: CTRL low = RF2 (50R, cal off), high = RF1 -> splitter"})
W("CAL_IN", (jcal, "1"), (usw, "7"))
N(usw, "13", "GND"); N(usw, "15", "GND"); N(usw, "14", "CAL_EN"); N(usw, "17", "GND")
on("GND", usw, "1", "3", "4", "5", "6", "8", "9", "10", "12")
W("+5V_LO", (usw, "16"), (386.08, 139.7), (378.46, 139.7))
s.label_at((378.46, 139.7), (-1, 0), "+5V_LO")
LEFT.append(C("100n", 383.54, 139.7, "+5V_LO", up=True))
# PE42520 truth table (LS = 0): CTRL low -> RFC-RF2, high -> RFC-RF1 (datasheet Table 4; fixed 2026-11-30)
W("CAL_OFF", (usw, "11"), (398.78, 154.94))
R("49.9", 398.78, 154.94, "CAL_OFF", fields={"Description": "Cal-off termination (RF2, CAL_EN low)"})
psc = add("LBand_Radar:GP2S1+", "PS", "GP2S1+", 414.02, 154.94, 0, fields={"Description": "Cal splitter"})
W("CAL_SW", (usw, "2"), (401.32, 149.86), (401.32, 154.94), (psc, "2"))
N(psc, "13", "GND"); on("GND", psc, "1", "3", "4", "5", "6", "8", "10", "11", "12")
N(psc, "7", "CAL_H"); N(psc, "9", "CAL_V")
rl = add("Device:R", "R", "1k", 551.18, 167.64, 0, R0402)
N(rl, "1", "+5V_LO")
dl = add("Device:LED", "D", "GRN", 551.18, 175.26, 90, "LED_SMD:LED_0603_1608Metric", fields={"Description": "+5V_LO present"})
W("LED_5V", (rl, "2"), (dl, "2")); N(dl, "1", "GND")
for i, n in enumerate(["+12V_IN", "VIN12", "BUCK_OUT", "VIN_LO", "VIN_RXH", "VIN_RXV", "VIN_CP", "GND"]):
    s.flag(462.28 + (i % 4) * 20.32, 160.02 + (i // 4) * 17.78, n)

# =========================================================================== RX CHANNELS


def channel(ch, yc, rail):
    text(f"RX-{ch}: SMA -> HPF 440 MHz -> LPF 2.5 GHz -> cal tap -> PSA4-5043+ -> pad -> balun -> ADL5380 -> 90 deg network (5 MHz) "
         f"-> AD8130 -> 200R + LPF 15 MHz -> Red Pitaya {'IN1' if ch == 'H' else 'IN2'}", 160, yc - 40, 2.0)
    j = coax(f"RX_{ch}", 17.78, yc, desc=f"RX-{ch} antenna")
    cin = Ch("100p", 30.48, yc)
    W(f"{ch}_RFIN", (j, "1"), (cin, "1"))
    fa = add("RF_Filter:HFCN-440", "FL", "HFCN-440+", 48.26, yc, 0)
    fb_ = add("RF_Filter:LFCN-2500", "FL", "LFCN-2500+", 73.66, yc, 0)
    W(f"{ch}_HPF", (cin, "2"), (fa, "1"))
    W(f"{ch}_LPF", (fa, "3"), (fb_, "1"))
    for f in (fa, fb_):
        N(f, "2", "GND"); on("GND", f, "4")
    rinj = add("Device:R", "R", "1k", 88.9, yc - 3.81, 0, R0402,
               fields={"Description": "Cal injection tap (~ -32 dB), at the RX line"})
    LEFT.append(rinj)
    W(f"CAL_{ch}", (rinj, "1"), (88.9, yc - 15.24))
    s.label_at((88.9, yc - 15.24), (0, -1), f"CAL_{ch}")
    W(f"CAL_{ch}", (rinj, "1"), (96.52, yc - 7.62))
    R("49.9", 96.52, yc - 7.62, f"CAL_{ch}", up=True, fields={"Description": "Cal line termination"})
    clni = Ch("100p", 96.52, yc)
    W(f"{ch}_INJ", (fb_, "3"), (rinj, "2"), (clni, "1"))
    u = add("LBand_Radar:PSA4-5043+", "U", "PSA4-5043+", 111.76, yc, 0)
    W(f"{ch}_LNAIN", (clni, "2"), (u, "3"))
    N(u, "2", "GND"); on("GND", u, "4")
    l1 = add("Device:L", "L", "33nH", 121.92, yc - 7.62, 0, L0402,
             fields={"Description": "RF choke, RF side: SRF 2.8 GHz", "MPN": "Coilcraft 0402HP-33NXJLU"})
    LEFT.append(l1)
    l2 = hz("Device:L", "L", "150nH", 125.73, yc - 11.43, "LBand_Radar:L_Coilcraft_1812SMS",
            fields={"Description": "RF choke, supply side", "MPN": "Coilcraft 1812SMS-R15JLC"})
    on(f"{ch}_LNAL", l1, "1"); on(f"{ch}_LNAL", l2, "1")
    clno = Ch("100p", 127.0, yc)
    W(f"{ch}_LNAOUT", (u, "1"), (121.92, yc), (clno, "1"))
    W(f"{ch}_LNAOUT", (121.92, yc), (l1, "2"))
    rv = Rh("0", 158.75, yc - 11.43)
    W(f"{ch}_LNAVD", (l2, "2"), (rv, "1"))
    C("100p", 134.62, yc - 11.43, f"{ch}_LNAVD", up=True)
    C("100n", 144.78, yc - 11.43, f"{ch}_LNAVD", up=True)
    N(rv, "2", rail)
    rps = Rh("0", 140.97, yc, fields={"Description": "Pad series (0R; pad for strong direct coupling)"})
    W(f"{ch}_PAD", (clno, "2"), (rps, "1"))
    R("DNP", 134.62, yc, f"{ch}_PAD", dnp=True)
    t = add("LBand_Radar:TCM1-63AX+", "T", "TCM1-63AX+", 160.02, yc + 2.54, 0)
    W(f"{ch}_BAL", (rps, "2"), (t, "3"))
    R("DNP", 147.32, yc, f"{ch}_BAL", dnp=True)
    gd(t, "2"); s.nc(t, "1"); s.nc(t, "5")
    crp = Ch("100p", 172.72, yc); crn = Ch("100p", 172.72, yc + 5.08)
    BELOW.add(crn)
    W(f"{ch}_SP", (t, "6"), (crp, "1")); W(f"{ch}_SN", (t, "4"), (crn, "1"))
    d = add("LBand_Radar:ADL5380", "U", "ADL5380ACPZ", 205.74, yc + 7.62, 0)
    W(f"{ch}_RFP", (crp, "2"), (d, "22"))
    W(f"{ch}_RFN", (crn, "2"), (187.96, yc + 5.08), (187.96, yc + 2.54), (d, "21"))
    N(d, "9", f"LO_{ch}_P"); N(d, "10", f"LO_{ch}_N")
    N(d, "7", "GND")
    radj = Rh("1.5k", 182.88, yc + 20.32, fields={"Description": "RADJ to VS: BB common mode ~2.5 V"})
    BELOW.add(radj)
    W(f"{ch}_ADJ", (d, "19"), (190.5, yc + 15.24), (190.5, yc + 20.32), (radj, "2")); N(radj, "1", rail)
    yv = yc - 20.32
    W(rail, (d, "6"), (203.2, yv), (264.16, yv))
    W(rail, (d, "13"), (205.74, yv)); W(rail, (d, "24"), (208.28, yv))
    W(rail, (203.2, yv), (198.12, yv))
    s.label_at((198.12, yv), (-1, 0), rail)
    for k, x in enumerate((213.36, 223.52, 233.68, 243.84, 254.0, 264.16)):
        C("100p" if k % 2 == 0 else "100n", x, yv, rail, up=True)
    N(d, "1", "GND"); on("GND", d, "2", "5", "8", "11", "14", "17", "18", "20", "23", "25")
    s.nc(d, "12")
    # 90 deg network (rows 5.08 apart, parts staggered so the labels do not collide)
    cip = Ch("100n", 226.06, yc); rip = Rh("976", 241.3, yc)
    W(f"{ch}_IP", (d, "3"), (cip, "1")); W(f"{ch}_IPC", (cip, "2"), (rip, "1"))
    cqp = Ch("33p C0G", 233.68, yc + 5.08, fields={"Description": "90 deg network: 1/(2 pi 5 MHz 1k) = 31.8 pF"})
    W(f"{ch}_QP", (d, "16"), (220.98, yc + 12.7), (220.98, yc + 5.08), (cqp, "1"))
    cin_ = Ch("100n", 226.06, yc + 10.16); rin = Rh("976", 241.3, yc + 10.16)
    W(f"{ch}_IN", (d, "4"), (219.71, yc + 2.54), (219.71, yc + 10.16), (cin_, "1"))
    W(f"{ch}_INC", (cin_, "2"), (rin, "1"))
    cqn = Ch("33p C0G", 233.68, yc + 15.24)
    W(f"{ch}_QN", (d, "15"), (cqn, "1"))
    a = add("LBand_Radar:AD8130", "U", "AD8130ARZ", 276.86, yc + 2.54, 0)
    W(f"{ch}_NP", (rip, "2"), (250.19, yc), (a, "1"))
    W(f"{ch}_NP", (cqp, "2"), (250.19, yc + 5.08), (250.19, yc))
    W(f"{ch}_NN", (rin, "2"), (250.19, yc + 10.16), (255.27, yc + 10.16), (255.27, yc + 5.08), (a, "8"))
    W(f"{ch}_NN", (cqn, "2"), (250.19, yc + 15.24), (250.19, yc + 10.16))
    R("1k", 260.35, yc, f"{ch}_NP", up=True, fields={"Description": "Rb: node bias + level (gain trim)"})
    R("1k", 252.73, yc + 10.16, f"{ch}_NN", fields={"Description": "Rb: node bias + level (gain trim)"})
    W(rail, (a, "7"), (274.32, yc - 10.16), (287.02, yc - 10.16)); W(rail, (a, "3"), (279.4, yc - 10.16))
    s.label_at((287.02, yc - 10.16), (1, 0), rail)
    LEFT.append(C("100n", 284.48, yc - 10.16, rail, up=True))
    N(a, "4", "GND")
    W("-4V5", (a, "2"), (274.32, yc + 20.32), (264.16, yc + 20.32))
    s.label_at((264.16, yc + 20.32), (-1, 0), "-4V5")
    C("100n", 269.24, yc + 20.32, "-4V5")
    rf = add("Device:R", "R", "3k", 292.1, yc + 3.81, 0, R0402, fields={"Description": "RF: G = 1 + RF/RG = 4 (set at bring-up)"})
    W(f"{ch}_AOUT", (a, "6"), (rf, "1"))
    W(f"{ch}_FB", (a, "5"), (289.56, yc + 5.08), (289.56, yc + 7.62), (rf, "2"))
    LEFT.append(R("1k", 289.56, yc + 7.62, f"{ch}_FB", fields={"Description": "RG"}))
    rso = Rh("200", 300.99, yc, fields={"Description": "LPF source termination"})
    W(f"{ch}_AOUT", (rf, "1"), (rso, "1"))
    lf = hz("Device:L", "L", "3.9uH", 318.77, yc, L0805, fields={"Description": "LPF 3rd order Butterworth 15 MHz, 200R", "MPN": "Coilcraft 0805LS-392"})
    W(f"{ch}_LPF1", (rso, "2"), (lf, "1"))
    C("56p C0G", 309.88, yc, f"{ch}_LPF1")
    jif = coax(f"IF_{ch}", 353.06, yc, rot=0, desc=f"IF to Red Pitaya {'IN1' if ch == 'H' else 'IN2'} (LV, 1 MOhm)")
    W(f"{ch}_IF", (lf, "2"), (jif, "1"))
    C("47p C0G", 327.66, yc, f"{ch}_IF", fields={"Description": "LPF; coax capacitance adds (keep the cable short)"})
    R("200", 340.36, yc, f"{ch}_IF", fields={"Description": "LPF load termination"})


channel("H", 256.54, "+5V_RXH")
channel("V", 350.52, "+5V_RXV")

# =========================================================================== RED PITAYA HEADERS + HOLES
text("RED PITAYA E1 / E2 (stacking, pass-through): GND + E1 10 = DIO3_N -> CAL_EN", 400, 235, 1.5)
j8 = add("Connector_Generic:Conn_02x13_Odd_Even", "J8", "RP_E1", 419.1, 266.7, 0,
         "Connector_PinSocket_2.54mm:PinSocket_2x13_P2.54mm_Vertical",
         fields={"Description": "Red Pitaya E1 stacking header (pass-through)"})
N(j8, "25", "GND"); N(j8, "26", "GND")
USER_LED = ("7", "9", "11")        # E1 7 = DIO2_P, 9 = DIO3_P, 11 = DIO4_P (same pins on the SISO radar)
for n in range(1, 25):
    if n != 10 and str(n) not in USER_LED:
        s.nc(j8, str(n))
rce = Rh("1k", 436.88, 261.62)
W("CAL_EN_RP", (j8, "10"), (rce, "1"))
rcp = R("100k", 444.5, 261.62, "CAL_EN", fields={"Description": "CAL_EN pull-down: cal off by default"})
W("CAL_EN", (rce, "2"), (444.5, 261.62))
s.label_at((444.5, 261.62), (1, 0), "CAL_EN")
# user LEDs (software status): GPIO -> 1k -> LED -> GND, about 1.3 mA at 3.3 V. Rows under the pins,
# 7.62 mm apart; pin 7 -> leftmost jog -> top row, so no wire crosses another
x7_, _ = P(j8, "7")
y11_ = P(j8, "11")[1]
for k, pin in enumerate(USER_LED, 1):
    pp = P(j8, pin)
    xj, yr = x7_ - 15.24 + 2.54 * (k - 1), y11_ + 10.16 + 7.62 * (k - 1)
    rl_ = Rh("1k", x7_ - 22.86, yr, fields={"Description": f"User LED {k} series resistor"})
    W(f"USR{k}_RP", (j8, pin), (xj, pp[1]), (xj, yr), (rl_, "2"))
    dk = add("Device:LED", "D", "YEL", x7_ - 31.75, yr, 0, "LED_SMD:LED_0603_1608Metric",
             fields={"Description": f"User LED {k} (Red Pitaya E1 pin {pin}, high = on)"})
    W(f"USR{k}", (dk, "2"), (rl_, "1"))
    gd(dk, "1")
text("User LEDs: E1 7 / 9 / 11 (DIO2_P / DIO3_P / DIO4_P), high = on", x7_ - 38.0, y11_ + 34.0, 1.27)
j9 = add("Connector_Generic:Conn_02x13_Odd_Even", "J9", "RP_E2", 464.82, 266.7, 0,
         "Connector_PinSocket_2.54mm:PinSocket_2x13_P2.54mm_Vertical",
         fields={"Description": "Red Pitaya E2 stacking header (pass-through; SPI used by the TX board)"})
for n in (12, 22, 25, 26):
    N(j9, str(n), "GND")
for n in range(1, 25):
    if n not in (12, 22):
        s.nc(j9, str(n))
for i in range(4):
    h = add("Mechanical:MountingHole_Pad", "H", "M3", 419.1 + i * 12.7, 304.8, 0, "LBand_Radar:MountingHole_3.2mm_M3_Pad5.0")
    N(h, "1", "GND")


def check():
    import sch_tidy as t
    exp = json.loads(EXPECTED.read_text(encoding="utf-8"))
    kn = t.kicad_nets(OUT)
    kg = {frozenset(p) for p in kn.values() if len(p) > 1}
    eg = {frozenset(e["pins"]) for e in exp if len(e["pins"]) > 1}
    bad = 0
    for g_ in eg - kg:
        print("EXPECTED, not in KiCad:", sorted(g_)[:10]); bad += 1
    for g_ in kg - eg:
        print("KiCad, not expected:  ", sorted(g_)[:10]); bad += 1
    print("netlist", "OK" if not bad else f"{bad} differences")


if __name__ == "__main__":
    if "--check" in sys.argv:
        check()
        sys.exit()
    OUT.parent.mkdir(exist_ok=True)
    s.write(OUT)
    EXPECTED.write_text(json.dumps(s.expected_nets(), indent=1), encoding="utf-8")
    import sch_tidy as t
    sc = t.Schem(OUT)
    for r_, sym in sc.syms.items():
        if len(sc.pins(r_)) == 2 and not r_.startswith("J"):
            sc.fields(r_)
    for r_ in LEFT:
        sc.fields(r_, side="left")
    for r_ in HZ:
        x_, y_, _ = sc._at(sc.syms[r_])
        dy = (3.81, 5.72) if r_ in BELOW else (-5.72, -3.81)
        sc.set_field(r_, "Reference", x_, y_ + dy[0], ang=90)
        if not t.find(t.prop(sc.syms[r_], "Value"), "hide"):
            sc.set_field(r_, "Value", x_, y_ + dy[1], ang=90)
    for r_, (fx, fy) in FIELD_AT.items():
        sc.set_field(r_, "Value", fx, fy)
    sc.save()
    print(f"wrote {OUT}")
