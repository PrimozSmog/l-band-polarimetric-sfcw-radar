"""Write route_rxp.py output into the dual-RX board, add the GND zones (F.Cu, In1, In2, B.Cu) and fill.
KiCad python, PCB editor closed.

    "C:/Program Files/KiCad/10.0/bin/python.exe" tools/route/apply_routes_rxp.py routes.json RX_board/RX_board.kicad_pcb
"""
import json
import sys

import pcbnew

R = json.load(open(sys.argv[1]))
b = pcbnew.LoadBoard(sys.argv[2])
mm = pcbnew.FromMM
nets = b.GetNetsByName()
LAY = {"F": pcbnew.F_Cu, "B": pcbnew.B_Cu}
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

if not any(z.GetNetname() == "GND" for z in b.Zones()):
    gnd = nets["GND"]
    for L in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):
        z = pcbnew.ZONE(b)
        z.SetLayer(L)
        z.SetNet(gnd)
        ol = z.Outline()
        ol.NewOutline()
        for x, y in ((99.9, 99.9), (195.1, 99.9), (195.1, 160.1), (99.9, 160.1)):
            ol.Append(mm(x), mm(y))
        z.SetLocalClearance(mm(0.2))
        z.SetMinThickness(mm(0.2))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THT_THERMAL)
        z.SetThermalReliefGap(mm(0.3))
        z.SetThermalReliefSpokeWidth(mm(0.4))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        z.SetAssignedPriority(0)
        b.Add(z)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(sys.argv[2])
print(f"added {len(R['tracks'])} tracks, {len(R['vias'])} vias; zones filled; failed: {len(R.get('failed', []))}")
