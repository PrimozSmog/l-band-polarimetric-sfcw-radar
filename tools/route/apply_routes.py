"""Write routes.json into RX_board.kicad_pcb: tracks, vias, planes/pours, zone fill.
Removes existing tracks/vias/zones first.  KiCad python, PCB editor closed.

    "C:/Program Files/KiCad/10.0/bin/python.exe" tools/route/apply_routes.py routes.json [board.kicad_pcb] [In2 net]
"""
import json
import sys
from pathlib import Path
import pcbnew

PCB = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).resolve().parents[2] / "RX_board" / "RX_board.kicad_pcb"
IN2_NET = sys.argv[3] if len(sys.argv) > 3 else "/+5V_RF"     # TX board: GND
R = json.load(open(sys.argv[1]))


def strip_copper(path):
    """Drop top-level segment/via/arc/zone blocks from the file text (KiCad 10's python
    corrupts its wrappers after removing zones, so do it before loading)."""
    t = path.read_text(encoding="utf-8")
    out, i, n = [], 0, len(t)
    while i < n:
        j = t.find("\n\t(", i)
        if j < 0:
            out.append(t[i:]); break
        out.append(t[i:j + 1])
        k, depth = j + 2, 0
        head = t[j + 3:j + 12]
        while True:                      # find the end of this depth-1 block
            c = t[k]
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0:
                    break
            elif c == '"':               # skip a quoted string (with \" escapes)
                k += 1
                while t[k] != '"':
                    k += 2 if t[k] == "\\" else 1
            k += 1
        if not head.startswith(("segment", "via", "arc", "zone")):
            out.append(t[j + 1:k + 1])
        i = k + 1
    path.write_text("".join(out), encoding="utf-8")


strip_copper(PCB)
b = pcbnew.LoadBoard(str(PCB))
mm = pcbnew.FromMM
nets = b.GetNetsByName()
LAY = {"F": pcbnew.F_Cu, "B": pcbnew.B_Cu}

bb = b.GetBoardEdgesBoundingBox()
x0, y0, x1, y1 = bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom()

for t in R["tracks"]:
    tr = pcbnew.PCB_TRACK(b)
    tr.SetStart(pcbnew.VECTOR2I(mm(t["x1"]), mm(t["y1"])))
    tr.SetEnd(pcbnew.VECTOR2I(mm(t["x2"]), mm(t["y2"])))
    tr.SetWidth(mm(t["w"]))
    tr.SetLayer(LAY[t["layer"]])
    tr.SetNet(nets[t["net"]])
    b.Add(tr)
for v in R["vias"]:
    via = pcbnew.PCB_VIA(b)
    via.SetPosition(pcbnew.VECTOR2I(mm(v["x"]), mm(v["y"])))
    via.SetViaType(pcbnew.VIATYPE_THROUGH)
    via.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    try:
        via.SetWidth(mm(v["d"]))
    except TypeError:
        via.SetWidth(pcbnew.F_Cu, mm(v["d"]))
    via.SetDrill(mm(v["drill"]))
    via.SetNet(nets[v["net"]])
    b.Add(via)



def zone(layer, net, clearance, prio=0):
    z = pcbnew.ZONE(b)
    z.SetLayer(layer)
    z.SetNet(nets[net])
    ol = z.Outline()
    ol.NewOutline()
    for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        ol.Append(x, y)
    z.SetLocalClearance(mm(clearance))
    z.SetMinThickness(mm(0.2))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THT_THERMAL)
    z.SetThermalReliefGap(mm(0.25))
    z.SetThermalReliefSpokeWidth(mm(0.3))
    z.SetAssignedPriority(prio)
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    b.Add(z)
    return z


zone(pcbnew.F_Cu, "GND", 0.25)
zone(pcbnew.B_Cu, "GND", 0.25)
zone(pcbnew.In1_Cu, "GND", 0.2)
zone(pcbnew.In2_Cu, IN2_NET, 0.25)

pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(str(PCB))
print(f"applied {len(R['tracks'])} tracks, {len(R['vias'])} vias, 4 zones; saved")
