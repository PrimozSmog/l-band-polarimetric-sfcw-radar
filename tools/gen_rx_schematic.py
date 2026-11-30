"""Generate RX_board/RX_board.kicad_sch (KiCad 10) from the netlist described below.

    python tools/gen_symbols.py        # library first
    python tools/gen_rx_schematic.py   # writes the schematic + expected_nets.json

Connections are made with short wire stubs + local net labels (GND uses the
power symbol), so the drawing is tidy to hand-edit afterwards in Eeschema.
tools/check_netlist.py compares KiCad's exported netlist with the intent.

NOTE: this regenerates the whole sheet; hand edits in Eeschema are lost if you
re-run it. Once you start editing in KiCad, treat the .kicad_sch as the source.
"""
import json
import math
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KICAD_SYM = Path(r"C:/Program Files/KiCad/10.0/share/kicad/symbols")
LOCAL_LIB = ROOT / "lib" / "LBand_Radar.kicad_sym"
OUT = ROOT / "RX_board" / "RX_board.kicad_sch"
EXPECTED = ROOT / "RX_board" / "expected_nets.json"
PROJECT = "RX_board"
G = 2.54


# --- S-expression parse / serialize ------------------------------------------

class Sym(str):
    """Unquoted atom."""


def parse(text):
    tokens, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c in "()":
            tokens.append(c); i += 1
        elif c.isspace():
            i += 1
        elif c == '"':
            j, buf = i + 1, []
            while text[j] != '"':
                if text[j] == "\\":
                    j += 1
                buf.append(text[j]); j += 1
            tokens.append("".join(buf)); i = j + 1
        else:
            j = i
            while j < n and not text[j].isspace() and text[j] not in "()":
                j += 1
            tokens.append(Sym(text[i:j])); i = j
    stack = [[]]
    for t in tokens:
        if t == "(":
            stack.append([])
        elif t == ")":
            done = stack.pop(); stack[-1].append(done)
        else:
            stack[-1].append(t)
    return stack[0][0]


def ser(x, ind=0):
    if isinstance(x, list):
        if not any(isinstance(e, list) for e in x):
            return "(" + " ".join(ser(e) for e in x) + ")"
        head = []
        rest = list(x)
        while rest and not isinstance(rest[0], list):
            head.append(ser(rest.pop(0)))
        pad = "\t" * (ind + 1)
        body = "\n".join(pad + ser(e, ind + 1) for e in rest)
        return "(" + " ".join(head) + "\n" + body + "\n" + "\t" * ind + ")"
    if isinstance(x, Sym):
        return str(x)
    if isinstance(x, (int, float)):
        return f"{round(x, 4):g}"
    return '"' + str(x).replace("\\", "\\\\").replace('"', '\\"') + '"'


def find(node, key):
    return [e for e in node if isinstance(e, list) and e and e[0] == key]


# --- Library access ------------------------------------------------------------

_libs = {}


def lib(name):
    if name not in _libs:
        path = LOCAL_LIB if name == "LBand_Radar" else KICAD_SYM / f"{name}.kicad_sym"
        tree = parse(path.read_text(encoding="utf-8"))
        _libs[name] = {e[1]: e for e in find(tree, "symbol")}
    return _libs[name]


def flat_symbol(lib_name, name):
    """Return a flattened copy of a library symbol (resolves `extends`)."""
    import copy
    s = copy.deepcopy(lib(lib_name)[name])
    ext = find(s, "extends")
    if not ext:
        return s
    parent = flat_symbol(lib_name, ext[0][1])
    child_props = {p[1]: p for p in find(s, "property")}
    out = [Sym("symbol"), name]
    for e in parent[2:]:
        if isinstance(e, list) and e[0] == "property" and e[1] in child_props:
            out.append(child_props.pop(e[1]))
        elif isinstance(e, list) and e[0] == "symbol":
            sub = list(e)
            sub[1] = sub[1].replace(parent[1], name, 1)
            out.append(sub)
        else:
            out.append(e)
    # extra child-only properties go before the unit sub-symbols
    idx = next(i for i, e in enumerate(out) if isinstance(e, list) and e[0] == "symbol")
    for p in child_props.values():
        out.insert(idx, p)
    return out


def pins_of(symdef):
    pins = []
    for sub in find(symdef, "symbol"):
        for p in find(sub, "pin"):
            at = find(p, "at")[0]
            num = find(p, "number")[0][1]
            pins.append((num, float(at[1]), float(at[2]), float(at[3])))
    return pins


# --- Schematic builder -------------------------------------------------------

def U():
    return str(uuid.uuid4())


class Sch:
    def __init__(self):
        self.root_uuid = U()
        self.lib_symbols = {}
        self.items = []
        self.parts = {}          # ref -> dict
        self.parent = {}         # union-find for expected connectivity

    # union-find over "REF.PIN" and "net:NAME"
    def _f(self, a):
        self.parent.setdefault(a, a)
        while self.parent[a] != a:
            self.parent[a] = self.parent[self.parent[a]]
            a = self.parent[a]
        return a

    def _u(self, a, b):
        self.parent[self._f(a)] = self._f(b)

    def add(self, lib_id, ref, value, x, y, rot=0, footprint=None, dnp=False,
            fields=None, hide_value=False):
        ln, nm = lib_id.split(":")
        if lib_id not in self.lib_symbols:
            s = flat_symbol(ln, nm)
            s[1] = lib_id
            self.lib_symbols[lib_id] = s
        sd = self.lib_symbols[lib_id]
        props = {p[1]: p for p in find(sd, "property")}
        pins = pins_of(sd)
        part = dict(lib_id=lib_id, ref=ref, x=x, y=y, rot=rot,
                    pins={num: (px, py, pa) for num, px, py, pa in pins})
        self.parts[ref] = part
        is_power = ref.startswith("#")
        node = [Sym("symbol"), [Sym("lib_id"), lib_id], [Sym("at"), x, y, rot],
                [Sym("unit"), 1], [Sym("body_style"), 1],
                [Sym("exclude_from_sim"), Sym("no")], [Sym("in_bom"), Sym("no" if is_power else "yes")],
                [Sym("on_board"), Sym("no" if is_power else "yes")],
                [Sym("in_pos_files"), Sym("no" if is_power else "yes")],
                [Sym("dnp"), Sym("yes" if dnp else "no")], [Sym("uuid"), U()]]
        vals = {"Reference": ref, "Value": value}
        if footprint is not None:
            vals["Footprint"] = footprint
        if fields:
            vals.update(fields)
        names = ["Reference", "Value", "Footprint", "Datasheet", "Description"] + \
            [k for k in vals if k not in ("Reference", "Value", "Footprint", "Datasheet", "Description")]
        for k in names:
            lp = props.get(k)
            v = vals.get(k, lp[2] if lp else "")
            if lp:
                at = find(lp, "at")[0]
                px, py = float(at[1]), float(at[2])
            else:
                px, py = 0.0, 0.0
            ax, ay = self.tf(part, px, py)
            hide = k not in ("Reference", "Value") or (k == "Value" and hide_value) or \
                (lp is not None and find(lp, "hide") and k == "Reference" and is_power)
            if is_power and k == "Value" and lp is not None and find(lp, "hide"):
                hide = True
            prop = [Sym("property"), k, v, [Sym("at"), round(ax, 3), round(ay, 3), 0]]
            if hide:
                prop.append([Sym("hide"), Sym("yes")])
            prop += [[Sym("show_name"), Sym("no")], [Sym("do_not_autoplace"), Sym("no")],
                     [Sym("effects"), [Sym("font"), [Sym("size"), 1.27, 1.27]]]]
            node.append(prop)
        for num in sorted({p[0] for p in pins}, key=lambda s: (len(s), s)):
            node.append([Sym("pin"), num, [Sym("uuid"), U()]])
        node.append([Sym("instances"), [Sym("project"), PROJECT,
                     [Sym("path"), "/" + self.root_uuid, [Sym("reference"), ref], [Sym("unit"), 1]]]])
        self.items.append(node)
        return part

    @staticmethod
    def tf(part, px, py):
        r = math.radians(part["rot"])
        rx = px * math.cos(r) - py * math.sin(r)
        ry = px * math.sin(r) + py * math.cos(r)
        return part["x"] + rx, part["y"] - ry

    def pin_pos(self, ref, num):
        part = self.parts[ref]
        px, py, pa = part["pins"][num]
        x, y = self.tf(part, px, py)
        out = math.radians(pa + 180 + part["rot"])
        d = (round(math.cos(out)), -round(math.sin(out)))
        return (round(x, 3), round(y, 3)), d

    def wire(self, a, b):
        self.items.append([Sym("wire"), [Sym("pts"), [Sym("xy"), a[0], a[1]], [Sym("xy"), b[0], b[1]]],
                           [Sym("stroke"), [Sym("width"), 0], [Sym("type"), Sym("default")]],
                           [Sym("uuid"), U()]])

    def label_at(self, pos, d, net):
        ang, just = {(1, 0): (0, "left"), (-1, 0): (180, "right"),
                     (0, -1): (90, "left"), (0, 1): (270, "right")}[d]
        self.items.append([Sym("label"), net, [Sym("at"), pos[0], pos[1], ang],
                           [Sym("effects"), [Sym("font"), [Sym("size"), 1.27, 1.27]],
                            [Sym("justify"), Sym(just), Sym("bottom")]],
                           [Sym("uuid"), U()]])

    def net(self, ref, num, net, stub=2.54):
        """Connect pin to a named net: wire stub + local label (GND -> power symbol)."""
        (x, y), d = self.pin_pos(ref, num)
        end = (round(x + d[0] * stub, 3), round(y + d[1] * stub, 3))
        self.wire((x, y), end)
        if net == "GND":
            rot = {(0, 1): 0, (0, -1): 180, (1, 0): 90, (-1, 0): 270}[d]
            self._gnd_count = getattr(self, "_gnd_count", 0) + 1
            self.add("power:GND", f"#PWR{self._gnd_count:03d}", "GND", end[0], end[1], rot)
        else:
            self.label_at(end, d, net)
        self._u(f"{ref}.{num}", f"net:{net}")

    def nets(self, ref, mapping):
        for num, n in mapping.items():
            self.net(ref, num, n)

    def nc(self, ref, num):
        (x, y), _ = self.pin_pos(ref, num)
        self.items.append([Sym("no_connect"), [Sym("at"), x, y], [Sym("uuid"), U()]])

    def link(self, ref_a, pin_a, ref_b, pin_b):
        """Direct wire between two pins (L-shaped if not aligned)."""
        a, _ = self.pin_pos(ref_a, pin_a)
        b, _ = self.pin_pos(ref_b, pin_b)
        if a[0] == b[0] or a[1] == b[1]:
            self.wire(a, b)
        else:
            mid = (b[0], a[1])
            self.wire(a, mid); self.wire(mid, b)
        self._u(f"{ref_a}.{pin_a}", f"{ref_b}.{pin_b}")

    def junction(self, pos):
        self.items.append([Sym("junction"), [Sym("at"), pos[0], pos[1]], [Sym("diameter"), 0],
                           [Sym("color"), 0, 0, 0, 0], [Sym("uuid"), U()]])

    def flag(self, x, y, net):
        self._flag_count = getattr(self, "_flag_count", 0) + 1
        self.add("power:PWR_FLAG", f"#FLG{self._flag_count:02d}", "PWR_FLAG", x, y, 0)
        self.wire((x, y), (x, y + G))
        if net != "GND":
            self.label_at((x, y + G), (0, 1), net)
        else:
            self._gnd_count = getattr(self, "_gnd_count", 0) + 1
            self.add("power:GND", f"#PWR{self._gnd_count:03d}", "GND", x, y + G, 0)

    def text(self, s, x, y, size=2.0):
        self.items.append([Sym("text"), s, [Sym("exclude_from_sim"), Sym("no")],
                           [Sym("at"), x, y, 0],
                           [Sym("effects"), [Sym("font"), [Sym("size"), size, size]],
                            [Sym("justify"), Sym("left"), Sym("bottom")]],
                           [Sym("uuid"), U()]])

    def expected_nets(self):
        groups = {}
        for k in list(self.parent):
            groups.setdefault(self._f(k), set()).add(k)
        out = []
        for g in groups.values():
            names = sorted(k[4:] for k in g if k.startswith("net:"))
            pins = sorted(k for k in g if not k.startswith("net:"))
            if pins:
                out.append({"names": names, "pins": pins})
        return out

    def write(self, path):
        doc = [Sym("kicad_sch"), [Sym("version"), Sym("20260101")], [Sym("generator"), "eeschema"],
               [Sym("generator_version"), "10.0"], [Sym("uuid"), self.root_uuid],
               [Sym("paper"), "A3"],
               [Sym("title_block"), [Sym("title"), "L-Band SFCW Radar - RX Board"],
                [Sym("date"), "2026-11-23"], [Sym("rev"), "0.4"],
                [Sym("company"), "FERI, University of Maribor"],
                [Sym("comment"), 1, "Homodyne IQ receiver, 500-2500 MHz, 12 V input"],
                [Sym("comment"), 2, "LNA PSA4-5043+ / baluns TCM1-63AX+ / IQ demod ADL5380 / BB AD8130 x2 (+/-5 V)"],
                [Sym("comment"), 3, "Author: Primoz Smogavec"]],
               [Sym("lib_symbols")] + list(self.lib_symbols.values())]
        doc += self.items
        doc += [[Sym("sheet_instances"), [Sym("path"), "/", [Sym("page"), "1"]]],
                [Sym("embedded_fonts"), Sym("no")]]
        path.write_text(ser(doc) + "\n", encoding="utf-8")


# --- Footprints -----------------------------------------------------------------
C0402 = "Capacitor_SMD:C_0402_1005Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
C0805 = "Capacitor_SMD:C_0805_2012Metric"
R0402 = "Resistor_SMD:R_0402_1005Metric"
L0603 = "Inductor_SMD:L_0603_1608Metric"
SMA = "Connector_Coaxial:SMA_Samtec_SMA-J-P-H-ST-EM1_EdgeMount"


def build():
    s = Sch()

    def C(ref, val, x, y, rot=0, fp=C0402, **kw):
        return s.add("Device:C", ref, val, x, y, rot, fp, **kw)

    def R(ref, val, x, y, rot=0, fp=R0402, **kw):
        return s.add("Device:R", ref, val, x, y, rot, fp, **kw)

    def cap2(ref, val, x, y, top, fp=C0402):
        """Vertical decoupling cap: pin 1 to net `top`, pin 2 to GND."""
        C(ref, val, x, y, 0, fp)
        s.net(ref, "1", top); s.net(ref, "2", "GND")

    # ============================ POWER ======================================
    # 12 V in -> polyfuse + Schottky -> LMR33630B buck (1.4 MHz) -> 6.24 V -> ferrite
    # -> LT3045 -> +5 V.  Values per LMR33630 datasheet Table 9-2 / Eq. 3 (VREF = 1 V)
    # and LT3045 pin functions.  L ripple = (12-6.24)*0.52/(1.4 MHz*3.3 uH) = 0.65 A (22 % of 3 A).
    # Auto PFM/PWM part: confirm fixed-frequency operation at the ~0.36 A RX load on the bench.
    s.text("POWER: 12 V in -> LMR33630 buck 6.24 V -> LT3045 +5 V (ultralow noise)", 20, 22)
    s.add("Connector:Barrel_Jack", "J5", "DC 12V", 22.86, 45.72, 0,
          "Connector_BarrelJack:BarrelJack_Horizontal",
          fields={"Description": "12 V DC input for standalone use (normally via J7 stack header), centre positive"})
    s.net("J5", "2", "GND"); s.net("J5", "1", "+12V_IN")
    s.add("Connector_Generic:Conn_01x04", "J7", "12V_STACK", 25.4, 76.2, 180,
          "Connector_PinSocket_2.54mm:PinSocket_1x04_P2.54mm_Vertical",
          fields={"Description": "Private 12 V stack header (power board -> TX/RX), not connected to Red Pitaya"})
    s.nets("J7", {"1": "+12V_IN", "2": "+12V_IN", "3": "GND", "4": "GND"})
    s.add("Device:Polyfuse", "F1", "0.5A hold", 40.64, 43.18, 90, "Fuse:Fuse_1206_3216Metric",
          fields={"Description": "Resettable fuse, 0.5 A hold, >= 16 V"})
    s.link("J5", "1", "F1", "1")
    s.add("Device:D_Schottky", "D1", "SS24", 53.34, 43.18, 180, "Diode_SMD:D_SMA",
          fields={"Description": "Reverse-polarity protection, 2 A 40 V Schottky"})
    s.link("F1", "2", "D1", "2"); s.net("D1", "1", "VIN12")
    cap2("C35", "10u/25V", 63.5, 53.34, "VIN12", "Capacitor_SMD:C_1210_3225Metric")
    cap2("C36", "220n", 71.12, 53.34, "VIN12")
    s.add("Regulator_Switching:LMR33630BDDA", "U7", "LMR33630BDDA", 93.98, 50.8, 0)
    s.nets("U7", {"2": "VIN12", "3": "VIN12", "1": "GND", "6": "BUCK_VCC",
                  "7": "BUCK_BOOT", "5": "BUCK_FB"})
    s.nc("U7", "4")
    cap2("C38", "1u", 78.74, 68.58, "BUCK_VCC", C0603)
    C("C37", "100n", 111.76, 38.1, 0); s.net("C37", "1", "BUCK_BOOT"); s.net("C37", "2", "BUCK_SW")
    s.add("Device:L", "L3", "3.3uH", 124.46, 48.26, 90, "Inductor_SMD:L_Coilcraft_XAL6030-XXX",
          fields={"Description": "Buck inductor, shielded, 20 mOhm, Isat >> 3 A",
                  "MPN": "Coilcraft XAL6030-332MEC"})
    s.link("U7", "8", "L3", "1"); s.net("L3", "2", "BUCK_OUT")
    s.net("U7", "8", "BUCK_SW")
    R("R25", "100k", 134.62, 68.58); s.net("R25", "1", "BUCK_OUT"); s.net("R25", "2", "BUCK_FB")
    R("R26", "19.1k", 142.24, 76.2); s.net("R26", "1", "BUCK_FB"); s.net("R26", "2", "GND")
    for i, ref in enumerate(["C39", "C40", "C41", "C42"]):  # 1.4 MHz: 2 x 22 uF (Table 9-2), 2 spare
        C(ref, "22u/16V", 149.86 + i * 7.62, 53.34, 0, "Capacitor_SMD:C_1210_3225Metric", dnp=(i >= 2))
        s.net(ref, "1", "BUCK_OUT"); s.net(ref, "2", "GND")
    s.add("Device:FerriteBead_Small", "FB4", "BLM18PG221SN1", 182.88, 43.18, 90, L0603,
          fields={"Description": "Post-buck filter ahead of LT3045"})
    s.nets("FB4", {"1": "BUCK_OUT", "2": "VIN"})
    s.text("VOUT = 1 V x (1 + 100k/19.1k) = 6.24 V", 100, 90, 1.27)

    cap2("C20", "10u/25V", 191.77, 53.34, "VIN", C0805)
    cap2("C21", "100n", 199.39, 53.34, "VIN")
    s.add("Regulator_Linear:LT3045xMSE", "U5", "LT3045EMSE", 223.52, 50.8, 0)
    s.nets("U5", {"1": "VIN", "4": "VIN", "6": "GND", "8": "LDO_SET", "9": "GND",
                  "7": "LDO_PGFB", "10": "+5V_LDO", "11": "+5V_LDO"})
    s.nc("U5", "5")
    R("R20", "49.9k 0.1%", 205.74, 73.66); s.net("R20", "1", "LDO_SET"); s.net("R20", "2", "GND")
    cap2("C22", "4.7u", 218.44, 73.66, "LDO_SET", C0603)
    R("R21", "143k", 246.38, 66.04); s.net("R21", "1", "+5V_LDO"); s.net("R21", "2", "LDO_PGFB")
    R("R22", "10k", 254.0, 73.66); s.net("R22", "1", "LDO_PGFB"); s.net("R22", "2", "GND")
    cap2("C23", "10u", 261.62, 53.34, "+5V_LDO", C0805)
    s.text("VOUT = 100 uA x 49.9k = 4.99 V; PG at 0.3 V x (1 + 143k/10k) = 4.59 V (PG unused)", 188, 90, 1.27)

    s.add("Connector_Generic:Conn_01x03", "JP1", "5V_SEL", 281.94, 45.72, 0,
          "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical",
          fields={"Description": "Jumper 1-2: on-board LDO (normal); 2-3: Red Pitaya E2 +5 V (bench test only, 0.5 A max)"})
    s.nets("JP1", {"1": "+5V_LDO", "2": "+5V", "3": "+5V_RP"})
    R("R23", "1k", 299.72, 40.64); s.net("R23", "1", "+5V"); s.net("R23", "2", "LED_A")
    s.add("Device:LED", "D2", "GRN", 299.72, 55.88, 90, "LED_SMD:LED_0603_1608Metric")
    s.nets("D2", {"2": "LED_A", "1": "GND"})

    # rail split
    s.text("RAIL SPLIT", 312, 22)
    for i, (ref, rail) in enumerate([("FB1", "+5V_RF"), ("FB2", "+5V_BB"), ("FB3", "+5V_CP")]):
        y = 33.02 + i * 12.7
        s.add("Device:FerriteBead_Small", ref, "BLM18PG221SN1", 317.5, y, 90, L0603)
        s.nets(ref, {"1": "+5V", "2": rail})
    cap2("C24", "10u", 335.28, 33.02, "+5V_RF", C0805)
    cap2("C25", "10u", 342.9, 33.02, "+5V_BB", C0805)
    cap2("C26", "1u", 350.52, 33.02, "+5V_CP", C0603)

    # power flags
    for i, n in enumerate(["VIN12", "VIN", "+5V", "+5V_RF", "+5V_BB", "+5V_CP", "-5V", "GND"]):
        s.flag(365.76 + (i % 4) * 10.16, 30.48 + (i // 4) * 15.24, n)

    # -5 V charge pump (bottom left). TPS60403 datasheet: CI = C(fly) = CO = 1 uF.
    s.text("-5 V for AD8130 (~25 mA): TPS60403, VO = -VI", 20, 205)
    s.add("Regulator_SwitchedCapacitor:TPS60403DBV", "U6", "TPS60403DBV", 40.64, 220.98, 0)
    s.nets("U6", {"2": "+5V_CP", "4": "GND", "5": "CP_FLY+", "3": "CP_FLY-", "1": "-5V_CP"})
    C("C27", "1u", 68.58, 226.06, 0, C0603); s.net("C27", "1", "CP_FLY+"); s.net("C27", "2", "CP_FLY-")
    cap2("C28", "2.2u", 78.74, 226.06, "-5V_CP", C0603)
    R("R24", "10", 91.44, 215.9, 90); s.net("R24", "1", "-5V_CP"); s.net("R24", "2", "-5V")
    cap2("C29", "10u", 106.68, 226.06, "-5V", C0805)

    # ============================ RF CHAIN ===================================
    y_rf = 124.46
    s.text("RF INPUT: HPF 500 MHz / LPF 2.5 GHz / LNA", 20, 104)
    s.add("Connector:Conn_Coaxial", "J1", "RF_IN", 25.4, y_rf, 180, SMA)
    s.net("J1", "2", "GND")
    C("C1", "100p", 38.1, y_rf, 90)
    s.add("RF_Filter:HFCN-440", "FL1", "HFCN-440+", 60.96, y_rf, 0)
    s.add("RF_Filter:LFCN-2500", "FL2", "LFCN-2500+", 88.9, y_rf, 0)
    C("C2", "100p", 109.22, y_rf, 90)
    s.add("LBand_Radar:PSA4-5043+", "U1", "PSA4-5043+", 124.46, y_rf, 0)
    C("C3", "100p", 149.86, y_rf, 90)
    s.add("LBand_Radar:TCM1-63AX+", "T1", "TCM1-63AX+", 170.18, y_rf + 2.54, 0)
    s.link("J1", "1", "C1", "1")
    s.link("C1", "2", "FL1", "1")
    s.link("FL1", "3", "FL2", "1")
    s.link("FL2", "3", "C2", "1")
    s.link("C2", "2", "U1", "3")
    s.link("U1", "1", "C3", "1")
    s.link("C3", "2", "T1", "3")
    for fl in ("FL1", "FL2"):
        s.net(fl, "2", "GND")
    s.net("U1", "2", "GND")
    s.net("T1", "2", "GND")
    # LNA bias (PSA4 Fig. 2): two-section choke, small L at the RF node (high SRF),
    # larger L behind it for impedance at 500 MHz; decoupled at the cold end.
    s.add("Device:L", "L1", "33nH", 137.16, y_rf - 12.7, 0, "Inductor_SMD:L_0402_1005Metric",
          fields={"Description": "RF choke, RF side: SRF 2.8 GHz, 490 mA",
                  "MPN": "Coilcraft 0402HP-33NXJLU", "Farnell": "2285849"})
    s.net("L1", "2", "LNA_OUT"); s._u("U1.1", "net:LNA_OUT")
    (px, py), _ = s.pin_pos("U1", "1")
    s.junction((px + 2.54, py)); s.wire((px + 2.54, py), (px + 2.54, py - 2.54))
    s.label_at((px + 2.54, py - 2.54), (0, -1), "LNA_OUT")
    s.net("L1", "1", "LNA_L")
    s.add("Device:L", "L2", "150nH", 149.86, 99.06, 90, "LBand_Radar:L_Coilcraft_1812SMS",
          fields={"Description": "RF choke, supply side: air core, SRF 0.75 GHz (L1 isolates above)",
                  "MPN": "Coilcraft 1812SMS-R15JLC"})
    s.nets("L2", {"1": "LNA_L", "2": "LNA_VD"})
    R("R1", "0", 165.1, 99.06, 90); s.net("R1", "2", "+5V_RF"); s.net("R1", "1", "LNA_VD")
    cap2("C4", "100p", 177.8, 106.68, "LNA_VD")
    cap2("C5", "100n", 185.42, 106.68, "LNA_VD")
    C("C6", "100p", 190.5, y_rf, 90); s.link("T1", "6", "C6", "1"); s.net("C6", "2", "RF_P")
    C("C7", "100p", 190.5, y_rf + 5.08, 90); s.link("T1", "4", "C7", "1"); s.net("C7", "2", "RF_N")
    s.nc("T1", "1"); s.nc("T1", "5")

    # ============================ LO CHAIN ===================================
    y_lo = 175.26
    s.text("LO INPUT (from TX board OUTB): optional pi attenuator (R2/R4 DNP, R3 0R) -> balun -> ADL5380 LO", 20, 157)
    s.add("Connector:Conn_Coaxial", "J2", "LO_IN", 25.4, y_lo, 180, SMA)
    s.net("J2", "2", "GND")
    R("R3", "0", 50.8, y_lo, 90,
      fields={"Description": "Pi pad series arm (3 dB: 17.6R, 6 dB: 37.4R)"})
    s.link("J2", "1", "R3", "1")
    R("R2", "292", 40.64, y_lo + 10.16, 0, dnp=True,
      fields={"Description": "Pi pad shunt (3 dB: 292R, 6 dB: 150R)"})
    s.net("R2", "1", "LO_J"); s.net("R2", "2", "GND"); s._u("J2.1", "net:LO_J")
    (px, py), _ = s.pin_pos("J2", "1")
    s.junction((px + 5.08, py)); s.wire((px + 5.08, py), (px + 5.08, py - 2.54)); s.label_at((px + 5.08, py - 2.54), (0, -1), "LO_J")
    R("R4", "292", 63.5, y_lo + 10.16, 0, dnp=True,
      fields={"Description": "Pi pad shunt (3 dB: 292R, 6 dB: 150R)"})
    s.net("R4", "1", "LO_PAD"); s.net("R4", "2", "GND")
    C("C8", "100p", 76.2, y_lo, 90)
    s.link("R3", "2", "C8", "1"); s._u("R3.2", "net:LO_PAD")
    (px, py), _ = s.pin_pos("R3", "2")
    s.junction((px + 5.08, py)); s.wire((px + 5.08, py), (px + 5.08, py - 2.54)); s.label_at((px + 5.08, py - 2.54), (0, -1), "LO_PAD")
    s.add("LBand_Radar:TCM1-63AX+", "T2", "TCM1-63AX+", 99.06, y_lo + 2.54, 0)
    s.link("C8", "2", "T2", "3")
    s.net("T2", "2", "GND")
    C("C9", "100p", 119.38, y_lo, 90); s.link("T2", "6", "C9", "1"); s.net("C9", "2", "LO_N")  # LO pair swapped for layout (180 deg LO phase)
    C("C10", "100p", 119.38, y_lo + 5.08, 90); s.link("T2", "4", "C10", "1"); s.net("C10", "2", "LO_P")
    s.nc("T2", "1"); s.nc("T2", "5")

    # ============================ ADL5380 ====================================
    s.text("IQ DEMODULATOR", 215, 130)
    s.add("LBand_Radar:ADL5380", "U2", "ADL5380ACPZ", 238.76, 157.48, 0)
    s.nets("U2", {"22": "RF_P", "21": "RF_N", "9": "LO_P", "10": "LO_N", "7": "GND",
                  "19": "ADL_ADJ", "1": "GND", "3": "I_P", "4": "I_N", "16": "Q_P", "15": "Q_N",
                  "6": "+5V_RF", "13": "+5V_RF", "24": "+5V_RF"})
    s.nc("U2", "12")
    R("R5", "1.5k", 210.82, 182.88, 0,
      fields={"Description": "RADJ 1.5k to VS for < 3 GHz (BB common mode ~2.5 V)"})
    s.net("R5", "1", "+5V_RF"); s.net("R5", "2", "ADL_ADJ")
    for i, (a, b) in enumerate([("C11", "C12"), ("C13", "C14"), ("C15", "C16")]):
        x = 218.44 + i * 15.24
        cap2(a, "100p", x, 205.74, "+5V_RF")
        cap2(b, "100n", x + 7.62, 205.74, "+5V_RF")
    s.text("One 100p + 100n pair at each VCC pin (6, 13, 24). ENBL low = enabled.", 210, 222, 1.27)

    # ============================ BASEBAND ===================================
    s.text("BASEBAND: AD8130, +/-5 V, REF = GND", 280, 104)
    s.text("G = 1 + Rf/Rg (Rg DNP -> G = 1)", 280, 109, 1.27)
    C("C17", "1n", 281.94, 130.81, 0, fields={"Description": "Diff. HF filter with 2x25R ADL5380 output R: ~3 MHz"})
    s.net("C17", "1", "I_P"); s.net("C17", "2", "I_N")
    C("C18", "1n", 281.94, 193.04, 0, fields={"Description": "Diff. HF filter with 2x25R ADL5380 output R: ~3 MHz"})
    s.net("C18", "1", "Q_P"); s.net("C18", "2", "Q_N")

    def bb(ch, uref, y, rf, rg, rs, cs, cd1, cd2, jref):
        s.add("LBand_Radar:AD8130", uref, "AD8130ARZ", 304.8, y, 0)
        s.nets(uref, {"1": f"{ch}_P", "8": f"{ch}_N", "7": "+5V_BB", "3": "+5V_BB",
                      "2": "-5V", "4": "GND", "5": f"{ch}_FB", "6": f"{ch}_AMP"})
        R(rf, "0", 325.12, y - 12.7, 90, fields={"Description": "Rf (OUT->FB)"})
        s.net(rf, "1", f"{ch}_FB"); s.net(rf, "2", f"{ch}_AMP")
        R(rg, "DNP", 325.12, y + 12.7, 0, dnp=True, fields={"Description": "Rg (FB->REF/GND), G = 1 + Rf/Rg"})
        s.net(rg, "1", f"{ch}_FB"); s.net(rg, "2", "GND")
        R(rs, "1k", 340.36, y, 90, fields={"Description": "Output RC with Cs: fc ~34 kHz (tau 4.7 us, fits ~150 us SFCW step)"})
        s.net(rs, "1", f"{ch}_AMP"); s.net(rs, "2", f"{ch}_OUT")
        C(cs, "4.7n C0G", 353.06, y + 7.62, 0)
        s.net(cs, "1", f"{ch}_OUT"); s.net(cs, "2", "GND")
        s.add("Connector:Conn_Coaxial", jref, f"{ch}_OUT", 375.92, y, 0, SMA)
        s.net(jref, "1", f"{ch}_OUT"); s.net(jref, "2", "GND")
        cap2(cd1, "100n", 289.56, y + 20.32, "+5V_BB")
        cap2(cd2, "100n", 297.18, y + 20.32, "-5V")

    bb("I", "U3", 139.7, "R6", "R7", "R8", "C19", "C30", "C31", "J3")
    bb("Q", "U4", 200.66, "R9", "R10", "R11", "C32", "C33", "C34", "J4")
    s.text("J3 -> Red Pitaya IN1, J4 -> IN2 (LV +/-1 V, 1 MOhm, DC coupled)", 330, 240, 1.27)


    # Red Pitaya extension connectors, pass-through stacking headers (2x13, 2.54 mm).
    # Only GND and E2 +5V are used here. E2 pin 21 is NOT grounded: GND on Gen 1, but
    # ADC CLK SEL on Gen 2 (grounding it selects external ADC clock). E2 pin 2 (-3.4 V
    # Gen 1 / -5 V Gen 2) and pin 11 (ext. common mode) are left alone.
    s.text("RED PITAYA E1 / E2 (stacking, pass-through)", 195, 232)
    s.add("Connector_Generic:Conn_02x13_Odd_Even", "J8", "RP_E1", 213.36, 254.0, 0,
          "Connector_PinSocket_2.54mm:PinSocket_2x13_P2.54mm_Vertical",
          fields={"Description": "Red Pitaya E1 stacking header (pass-through; long-pin stacking socket)"})
    s.nets("J8", {"25": "GND", "26": "GND"})
    for n in range(1, 25):
        s.nc("J8", str(n))
    s.add("Connector_Generic:Conn_02x13_Odd_Even", "J9", "RP_E2", 259.08, 254.0, 0,
          "Connector_PinSocket_2.54mm:PinSocket_2x13_P2.54mm_Vertical",
          fields={"Description": "Red Pitaya E2 stacking header (pass-through; SPI on pins 3-6 used by TX board)"})
    s.nets("J9", {"1": "+5V_RP", "12": "GND", "22": "GND", "25": "GND", "26": "GND"})
    for n in range(2, 25):
        if n not in (12, 22):
            s.nc("J9", str(n))
    # mounting holes
    for i in range(4):
        h = f"H{i + 1}"
        s.add("Mechanical:MountingHole_Pad", h, "M3", 139.7 + i * 12.7, 248.92, 0,
              "LBand_Radar:MountingHole_3.2mm_M3_Pad5.0")
        s.net(h, "1", "GND")
    return s


if __name__ == "__main__":
    sch = build()
    sch.write(OUT)
    EXPECTED.write_text(json.dumps(sch.expected_nets(), indent=1), encoding="utf-8")
    print(f"wrote {OUT}\nwrote {EXPECTED}")
