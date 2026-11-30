"""Remove redundant short stubs KiCad flags as dangling (separate process: KiCad python cannot reload).

    "C:/Program Files/KiCad/10.0/bin/python.exe" tools/tx_pcb_stubs.py TX_board/TX_board.kicad_pcb
"""
import math
import sys

import pcbnew

b = pcbnew.LoadBoard(sys.argv[1])
mm, MM = pcbnew.FromMM, pcbnew.ToMM


def connected(pt, t):
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetNetCode() == t.GetNetCode() and p.IsOnLayer(t.GetLayer()) and p.HitTest(pt, mm(0.05)):
                return True
    for o in b.GetTracks():
        if o is t or o.GetNetCode() != t.GetNetCode():
            continue
        if o.GetClass() == "PCB_VIA":
            if math.hypot(o.GetPosition().x - pt.x, o.GetPosition().y - pt.y) <= o.GetWidth(pcbnew.F_Cu) / 2:
                return True
        elif o.GetLayer() == t.GetLayer() and o.HitTest(pt, mm(0.02)):
            return True
    return False


KNOWN = [("/PA_EN", 149.3, 144.0, 0.25), ("/+5V_PA", 110.8, 119.9, 0.75)]     # redundant stubs KiCad flags as dangling
dead = [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and (
        (t.GetLength() < mm(0.3) and not (connected(t.GetStart(), t) and connected(t.GetEnd(), t))) or
        any(t.GetNetname() == n and t.GetLength() < mm(lmax) and min(math.hypot(MM(q.x) - x, MM(q.y) - y)
            for q in (t.GetStart(), t.GetEnd())) < 0.05 for n, x, y, lmax in KNOWN))]
for t in dead:
    b.Remove(t)
print("short dangling stubs removed:", len(dead))

pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(sys.argv[1])
print("saved")
