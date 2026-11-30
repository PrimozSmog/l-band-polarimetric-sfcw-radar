"""TX board, polarimetric version: add the TX coupler, TX-H/TX-V switch, cal switch + pad, and the
TX_POL / CAL_EN control lines to the base TX schematic (copied from the base project).

    python tools/edit_tx_pol.py      # run once on the copied base schematic

Keeps all base symbol UUIDs (the base PCB can be reused as a start). New parts are wired.
Design: DETAILED_DESIGN.md sections 2 and 5 (R1: blank OUTA while switching).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import gen_rx_schematic as g          # noqa: E402
import sch_tidy as t                  # noqa: E402
from gen_rx_schematic import Sym, find  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SCH = ROOT / "TX_board" / "TX_board.kicad_sch"
R0402, C0402, SMA = g.R0402, g.C0402, g.SMA

s = t.Schem(SCH)
assert "U6" not in s.syms, "already applied"
g.PROJECT = s.project
gen = g.Sch()
gen.root_uuid = s.root_uuid


def add(lib_id, ref, value, x, y, rot=0, fp=None, **kw):
    gen.add(lib_id, ref, value, x, y, rot, fp, **kw)


def remove_at(p):
    """Remove wires, labels, power symbols and no-connects anchored at p."""
    here = s.at_point(p)
    for w, other in here["wires"]:
        s._remove(w)
    for l in here["labels"]:
        s._remove(l)
    for q in here["power"]:
        s._remove(q)
    for n in list(s.items("no_connect")):
        if t.K(s._xy(n)) == t.K(p):
            s._remove(n)


# ---------------------------------------------------------------- remove J1 (TX OUT)
j1_1, j1_2 = s.pin("J1", "1"), s.pin("J1", "2")
fl_out = s.pin("FL1", "3")
for w, a, b in s.wires():
    if {t.K(a), t.K(b)} & {t.K(j1_1), t.K(j1_2)}:
        s._remove(w)
for p in (j1_1, j1_2, fl_out):
    for l in s.at_point(p)["labels"]:
        s._remove(l)
remove_at(j1_2)
for w, a, b in s.wires():                 # GND stub below J1
    if t.K(a) == t.K(j1_2) or t.K(b) == t.K(j1_2):
        s._remove(w)
s._remove(s.syms["J1"])
s.reindex()
# any label left on the FL1 output stub (TX_RF) goes too
for l in list(s.items("label")):
    if l[1] == "TX_RF":
        s._remove(l)

# ---------------------------------------------------------------- new parts
y0 = 190.5
add("LBand_Radar:RDC-20-252-5WX+", "DC1", "RDC-20-252-5WX+", 317.5, y0, 0, "LBand_Radar:Mini-Circuits_TT2315",
    fields={"Description": "TX directional coupler 20 dB (loopback tap), 30-2500 MHz, 5 W"})
add("Device:R", "R35", "49.9", 320.04, 204.47, 0, R0402,
    fields={"Description": "Coupler external termination (pad 4)"})
add("LBand_Radar:PE42520", "U6", "PE42520C-Z", 350.52, y0, 0,
    fields={"Description": "TX-H / TX-V switch, absorptive, 36 dBm CW, 20 dBm hot switch: blank OUTA while switching"})
add("Device:C", "C50", "100n", 356.87, 177.8, 90, C0402)
add("Connector:Conn_Coaxial", "J1", "TX_V", 373.38, 187.96, 0, SMA,
    fields={"Description": "TX-V antenna (RF1: TX_POL high)"})
add("Connector:Conn_Coaxial", "J3", "TX_H", 373.38, 203.2, 0, SMA,
    fields={"Description": "TX-H antenna (RF2: TX_POL low = default; PE42520 LS = 0 truth table)"})
add("Device:R", "R37", "150", 358.14, 232.41, 0, R0402,
    fields={"Description": "Cal pi pad shunt (6 dB: 150R; 10 dB: 96.3R; 3 dB: 292R)"})
add("Device:R", "R38", "37.4", 363.22, 228.6, 90, R0402,
    fields={"Description": "Cal pi pad series (6 dB: 37.4R; 10 dB: 71.2R; 3 dB: 17.6R)"})
add("Device:R", "R39", "150", 368.3, 232.41, 0, R0402,
    fields={"Description": "Cal pi pad shunt"})
add("Connector:Conn_Coaxial", "J4", "CAL_OUT", 378.46, 228.6, 0, SMA,
    fields={"Description": "Loopback signal to RX board CAL IN (always on, about -4.5 dBm; the cal on/off switch is on the RX board)"})
# control lines from Red Pitaya E1 (DIO2_N pin 8, DIO3_N pin 10)
add("Device:R", "R40", "1k", 58.42, 236.22, 90, R0402)
add("Device:R", "R41", "100k", 81.28, 240.03, 0, R0402,
    fields={"Description": "TX_POL pull-down: TX-H by default"})

# merge into the schematic
libs = find(s.tree, "lib_symbols")[0]
have = {e[1] for e in find(libs, "symbol")}
for lid, sd in gen.lib_symbols.items():
    if lid not in have:
        libs.append(sd)
s.libsyms = {e[1]: e for e in find(libs, "symbol")}
s.tree.extend(gen.items)
s.reindex()

P = s.pin
# ---------------------------------------------------------------- wiring
# FL1 out -> coupler in (route above the new block)
s.w(fl_out, (381.0, fl_out[1]), (381.0, 172.72), (302.26, 172.72), (302.26, y0), P("DC1", "1"))
s.w(P("DC1", "6"), P("U6", "7"))                                   # coupler out -> RFC
s.w(P("DC1", "2"), (312.42, 180.34))
s.w(P("DC1", "5"), (322.58, 180.34), (312.42, 180.34))
s.gnd((312.42, 180.34), "up")
s.w(P("DC1", "4"), P("R35", "1"))
s.gnd(P("R35", "2"))
# TX switch U6
s.w(P("U6", "13"), (337.82, P("U6", "13")[1])); s.gnd((337.82, P("U6", "13")[1]), "left")
s.w(P("U6", "15"), (337.82, P("U6", "15")[1])); s.gnd((337.82, P("U6", "15")[1]), "left")
s.w(P("U6", "14"), (337.82, P("U6", "14")[1])); s.label("TX_POL", (337.82, P("U6", "14")[1]), "left")
s.gnd(P("U6", "17"))
s.w(P("U6", "16"), (350.52, 177.8), P("C50", "1"))
s.w((350.52, 177.8), (345.44, 177.8)); s.label("+3V3_DIG", (345.44, 177.8), "left")
s.gnd(P("C50", "2"), "right")
s.w(P("U6", "2"), P("J1", "1")); s.gnd(P("J1", "2"))
s.w(P("U6", "11"), (363.22, P("U6", "11")[1]), (363.22, 203.2), P("J3", "1")); s.gnd(P("J3", "2"))
# coupled port -> cal switch U7
s.w(P("DC1", "3"), (314.96, 228.6), P("R38", "1"))                 # coupled port -> pi pad -> CAL OUT
s.gnd(P("R37", "2"))
s.w(P("R38", "2"), (368.3, 228.6), P("J4", "1"))
s.gnd(P("R39", "2")); s.gnd(P("J4", "2"))
# E1 control lines
for pin_ in ("8",):
    for n in list(s.items("no_connect")):
        if t.K(s._xy(n)) == t.K(P("J8", pin_)):
            s._remove(n)
s.w(P("J8", "8"), (50.8, P("J8", "8")[1]), (50.8, 236.22), P("R40", "1"))
s.w(P("R40", "2"), P("R41", "1")); s.label("TX_POL", P("R41", "1"), "right"); s.gnd(P("R41", "2"))

# ---------------------------------------------------------------- texts + title
s.set_text("TX: pi pad", "TX: PHA-1H+ -> LPF -> coupler -> TX-H / TX-V switch", x=300.0, y=162.56, size=1.27)
s.set_text("LOOP FILTER", size=1.5)
s.text("TX POL SWITCH + LOOPBACK TAP (blank OUTA by SPI while switching)", 300.0, 168.5, 1.27)
s.text("Cal: coupled port -> 6 dB pad -> CAL OUT (always on, ~ -4.5 dBm) -> RX board CAL IN (cal on/off switch there)", 300.0, 245.0, 1.27)
s.text("E1 8 = DIO2_N -> TX_POL (low = TX-H). CAL_EN (E1 10) is used on the RX board.", 12.0, 280.0, 1.27)
tb = find(s.tree, "title_block")[0]
for e in tb:
    if isinstance(e, list) and e[0] == "title":
        e[1] = "L-Band Polarimetric SFCW Radar - TX Board"
    if isinstance(e, list) and e[0] == "date":
        e[1] = "2026-11-30"
    if isinstance(e, list) and e[0] == "comment" and e[1] == 2:
        e[2] = "OUTA -> PA -> LPF -> coupler -> SPDT TX-H / TX-V; coupled -> 6 dB pad -> CAL OUT; OUTB -> LO OUT"
for r in ("R35", "R38", "R39", "R40", "R41", "C50"):
    s.fields(r)
s.fields("R37", side="left")
s.save()
print("saved", SCH)
