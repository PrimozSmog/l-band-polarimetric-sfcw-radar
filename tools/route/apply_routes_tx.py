"""Add route_tx_pol.py output to the TX board (keeps the existing copper), drop conflicting vias,
refill the zones. KiCad python, PCB editor closed.

    "C:/Program Files/KiCad/10.0/bin/python.exe" tools/route/apply_routes_tx.py routes.json board.kicad_pcb
"""
import json
import sys

import pcbnew

R = json.load(open(sys.argv[1]))
b = pcbnew.LoadBoard(sys.argv[2])
mm = pcbnew.FromMM
nets = b.GetNetsByName()
LAY = {"F": pcbnew.F_Cu, "B": pcbnew.B_Cu}
drop = set(R.get("remove_vias", []))
gone = [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and t.m_Uuid.AsString() in drop]
for t in gone:
    b.Remove(t)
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
# drop dangling new copper (track ends / vias that touch nothing of their net), repeat until stable
import math
new = [t for t in b.GetTracks() if t.m_Uuid.AsString() not in R.get("_old", [])]
pads = [(p, p.GetNetCode()) for f in b.GetFootprints() for p in f.Pads()]


def touches(pt, net, layer, me):
    for p, nc in pads:
        if nc == net and p.IsOnLayer(layer) and p.HitTest(pt, mm(0.05)):
            return True
    for t in b.GetTracks():
        if t is me or t.GetNetCode() != net:
            continue
        if t.GetClass() == "PCB_VIA":
            if math.hypot(t.GetPosition().x - pt.x, t.GetPosition().y - pt.y) <= t.GetWidth(pcbnew.F_Cu) / 2 + mm(0.02):
                return True
        elif t.GetLayer() == layer and t.HitTest(pt, mm(0.02)):
            return True
    return False


added = {(round(t["x1"], 3), round(t["y1"], 3), round(t["x2"], 3), round(t["y2"], 3)) for t in R["tracks"]}
for it in range(6):
    dead = []
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA":
            continue
        k = (round(pcbnew.ToMM(t.GetStart().x), 3), round(pcbnew.ToMM(t.GetStart().y), 3),
             round(pcbnew.ToMM(t.GetEnd().x), 3), round(pcbnew.ToMM(t.GetEnd().y), 3))
        if k not in added:
            continue
        if not touches(t.GetStart(), t.GetNetCode(), t.GetLayer(), t) or not touches(t.GetEnd(), t.GetNetCode(), t.GetLayer(), t):
            dead.append(t)
    for t in dead:
        b.Remove(t)
    print("dangling tracks removed:", len(dead))
    if not dead:
        break
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(sys.argv[2])
print(f"removed {len(gone)} vias, added {len(R['tracks'])} tracks, {len(R['vias'])} vias; zones refilled")
