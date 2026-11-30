"""TX board, polarimetric version: bring the base TX PCB up to the new schematic.

    kicad-cli sch export netlist --format kicadsexpr -o TX.net TX_board/TX_board.kicad_sch
    "C:/Program Files/KiCad/10.0/bin/python.exe" tools/tx_pcb_update.py TX_board/TX_board.kicad_pcb TX.net

1. adds the new footprints (DC1, U6, C50, R35, R37-R41, J3, J4), relinks J1, sets every pad's net
2. deletes the tracks / vias of the reworked nets and region (PA output chain, PA LDO cluster)
3. places: RF output chain going down (C49, FL1, DC1, U6), SMAs on the left edge
   (J2 LO OUT 110, J4 CAL OUT 126.5, J3 TX-V 137, J1 TX-H 152), PA LDO cluster moved to x 147-160.
Routing is done afterwards by tools/route/route_tx_pol.py. PCB editor must be closed.
"""
import sys
from pathlib import Path

import pcbnew

sys.path.insert(0, str(Path(__file__).parent))
from gen_rx_schematic import parse, find  # noqa: E402
from import_netlist import libdir, val    # noqa: E402

mm, MM = pcbnew.FromMM, pcbnew.ToMM
pcb_path, net_path = sys.argv[1], sys.argv[2]
b = pcbnew.LoadBoard(pcb_path)
tree = parse(Path(net_path).read_text(encoding="utf-8"))
comps = find(find(tree, "components")[0], "comp")
nets = find(find(tree, "nets")[0], "net")

# ------------------------------------------------------------------ nets
netinfo = {n.GetNetname(): n for n in b.GetNetInfo().NetsByName().values()} if False else {}
for name in [val(n, "name") for n in nets]:
    ni = b.FindNet(name)
    if ni is None:
        ni = pcbnew.NETINFO_ITEM(b, name)
        b.Add(ni)
    netinfo[name] = ni
pin_net = {}
for n in nets:
    for node in find(n, "node"):
        pin_net[(val(node, "ref"), val(node, "pin"))] = val(n, "name")

# ------------------------------------------------------------------ footprints
have = {f.GetReference(): f for f in b.GetFootprints()}
want = {val(c, "ref") for c in comps}
for ref, f in have.items():
    if ref not in want:
        print("removing", ref)
        b.Remove(f)
for c in comps:
    ref, value, fpid = val(c, "ref"), val(c, "value"), val(c, "footprint")
    sheet = val(find(c, "sheetpath")[0], "tstamps")
    path = pcbnew.KIID_PATH(sheet + val(c, "tstamps"))
    f = have.get(ref)
    if f is None or f.GetFPIDAsString() != fpid:
        if f is not None:
            b.Remove(f)
        lib, name = fpid.split(":", 1)
        f = pcbnew.FootprintLoad(str(libdir(lib)), name)
        assert f is not None, fpid
        f.SetFPIDAsString(fpid)
        f.SetReference(ref)
        f.SetPosition(pcbnew.VECTOR2I(mm(205), mm(110)))
        b.Add(f)
        print("added", ref, fpid)
    f.SetValue(value)
    f.SetPath(path)
    fields = {val(fl, "name"): (fl[2] if len(fl) > 2 else "") for fl in find(find(c, "fields")[0], "field")}         if find(c, "fields") else {}
    hv = {fl.GetName(): fl for fl in f.GetFields()}
    for k, v in fields.items():
        if k in ("Reference", "Value", "Footprint"):
            continue
        if k in hv:
            hv[k].SetText(str(v))
        else:
            fld = pcbnew.PCB_FIELD(f, f.GetNextFieldOrdinal(), k)
            fld.SetText(str(v)); fld.SetVisible(False); fld.SetLayer(pcbnew.F_Fab)
            f.Add(fld)
    props = {val(p, "name"): val(p, "value") for p in find(c, "property")}
    f.SetDNP("dnp" in props)
    for p in f.Pads():
        nn = pin_net.get((ref, p.GetNumber()))
        p.SetNet(netinfo[nn] if nn else b.FindNet(""))

# ------------------------------------------------------------------ delete old copper
DEL_NETS = {"/LPF_IN", "/PA_OUT", "/VIN_PA", "/PA_EN", "/PA_EN_RP", "/+5V_PA", "/SET_PA", "/PGFB_PA", "/TX_RF"}
for p in b.FindFootprintByReference("D3").Pads():          # LED net of the PA cluster
    DEL_NETS.add(p.GetNetname())
DEL_NETS.discard("GND")
BOX = (99.0, 135.0, 126.0, 159.0)                          # reworked corner: GND copper goes too


def inbox(pt):
    return BOX[0] <= MM(pt.x) <= BOX[2] and BOX[1] <= MM(pt.y) <= BOX[3]


ZONES = [(99.0, 119.0, 128.0, 160.0), (144.0, 134.5, 163.0, 151.5)]     # old GND vias here go (parts land on them)
kill = []
for t in b.GetTracks():
    net = t.GetNetname()
    if t.GetClass() == "PCB_VIA" and net == "GND" and any(
            x0 <= MM(t.GetPosition().x) <= x1 and y0 <= MM(t.GetPosition().y) <= y1 for x0, y0, x1, y1 in ZONES):
        kill.append(t)
        continue
    if net in DEL_NETS or net.startswith("unconnected") or net == "":
        kill.append(t)
    elif net == "GND" and (inbox(t.GetStart()) or inbox(t.GetEnd())):
        kill.append(t)
    elif t.GetClass() == "PCB_TRACK" and (inbox(t.GetStart()) and inbox(t.GetEnd())) and net not in ("/LO_RF",):
        kill.append(t)
for t in kill:
    b.Remove(t)
print("removed", len(kill), "tracks/vias")

# ------------------------------------------------------------------ placement


def place(ref, x, y, rot):
    f = b.FindFootprintByReference(ref)
    f.SetOrientationDegrees(rot)
    f.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
    return f


def pad_xy(ref, num):
    ps = [p for p in b.FindFootprintByReference(ref).Pads() if p.GetNumber() == num]
    p = max(ps, key=lambda q: q.GetSize().x * q.GetSize().y)
    return MM(p.GetPosition().x), MM(p.GetPosition().y)


def orient(ref, x, y, num, side):
    """Rotate so that pad `num` sits on `side` (up/down/left/right) of the part centre."""
    for rot in (0, 90, 180, 270):
        place(ref, x, y, rot)
        px, py = pad_xy(ref, num)
        dx, dy = px - x, py - y
        ok = {"up": dy < -abs(dx), "down": dy > abs(dx), "left": dx < -abs(dy), "right": dx > abs(dy)}[side]
        if ok:
            return rot
    raise ValueError(f"{ref}: no rotation puts pad {num} {side}")


COLX = 112.54                              # RF chain column (FL1 / coupler mainline)
for ref, y in (("J2", 110.0), ("J4", 126.5), ("J3", 137.0), ("J1", 152.0)):
    place(ref, 102.1, y, 180)
orient("C49", COLX, 135.0, "1", "up")
orient("FL1", COLX, 138.9, "1", "up")
dcx, dcy = COLX - 2.54, 145.8
place("DC1", dcx, dcy, 180)
assert pad_xy("DC1", "1")[1] < dcy and pad_xy("DC1", "1")[0] > dcx, "coupler IN must be top-right"
orient("U6", COLX + 0.25, 152.2, "7", "up")
orient("R35", 107.46, 151.0, "1", "up")
# cal pad: series R38 vertical in the CPL column, shunts R37 (coupler side) / R39 (SMA side)
orient("R38", 107.46, 132.8, "1", "down")
orient("R37", 106.2, 135.6, "1", "right")
orient("R39", 106.2, 130.0, "1", "right")
place("C50", 114.85, 155.4, 90)
# TX_POL divider near E1 pin 8
place("R40", 137.4, 151.3, 0)
place("R41", 140.0, 150.2, 90)
# PA LDO cluster: same arrangement as before, shifted (+44, -8); LED moved next to it
SHIFT = {"U5": (109.0, 150.0), "C11": (104.2, 148.6), "C12": (105.4, 145.6), "C13": (113.8, 153.4),
         "C14": (114.4, 147.6), "R7": (113.6, 151.6), "R8": (116.2, 150.0), "R9": (114.4, 155.2),
         "R28": (103.6, 153.4), "R29": (105.0, 153.4)}
for ref, (x, y) in SHIFT.items():
    f = b.FindFootprintByReference(ref)
    f.SetPosition(pcbnew.VECTOR2I(mm(x + 44.0), mm(y - 8.0)))
orient("R28", 148.4, 143.6, "2", "right")
orient("R29", 148.4, 145.5, "1", "up")
place("D3", 151.4, 149.0, 0)
place("R10", 154.6, 149.0, 0)

b.BuildConnectivity()
b.Save(pcb_path)
for ref in ("C49", "FL1", "DC1", "U6", "R35", "R37", "R38", "R39"):
    f = b.FindFootprintByReference(ref)
    print(ref, f.GetOrientationDegrees(), {p.GetNumber(): tuple(round(v, 2) for v in pad_xy(ref, p.GetNumber())) for p in f.Pads() if p.GetNumber()})
print("saved", pcb_path)
