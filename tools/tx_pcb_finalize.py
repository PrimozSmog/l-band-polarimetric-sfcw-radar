"""TX board finishing after routing: drop short dangling stubs, place silkscreen of the new / moved parts,
SMA labels. KiCad python, PCB editor closed.

    "C:/Program Files/KiCad/10.0/bin/python.exe" tools/tx_pcb_finalize.py TX_board/TX_board.kicad_pcb
"""
import math
import sys

import pcbnew

b = pcbnew.LoadBoard(sys.argv[1])
mm, MM = pcbnew.FromMM, pcbnew.ToMM
FPS = {f.GetReference(): f for f in b.GetFootprints()}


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


REF = {"R40": (136.0, 150.1, 0), "R41": (141.5, 150.2, 90), "R28": (146.5, 143.6, 0), "R29": (146.5, 145.5, 0),
       "C12": (151.6, 137.6, 0), "DC1": (110.0, 145.8, 0), "R35": (106.1, 151.0, 90), "U6": (109.6, 153.6, 0),
       "C50": (113.5, 156.9, 0), "R37": (108.9, 135.6, 90), "R38": (105.7, 132.9, 0), "R39": (108.9, 129.8, 90)}
for ref, (x, y, a) in REF.items():
    r = FPS[ref].Reference()
    r.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
    r.SetTextAngleDegrees(a)
    r.SetTextSize(pcbnew.VECTOR2I(mm(0.8), mm(0.8)))
    r.SetTextThickness(mm(0.12))

for ref in ("J1", "J3", "J4"):
    FPS[ref].Reference().SetVisible(False)
for d in list(b.GetDrawings()):
    if d.GetClass() == "PCB_TEXT" and d.GetText() in ("TX OUT",):
        b.Remove(d)
    elif d.GetClass() == "PCB_TEXT" and d.GetText() == "+12V":
        d.SetPosition(pcbnew.VECTOR2I(mm(161.2), mm(136.4)))
for txt, x, y in (("CAL", 106.0, 124.3), ("TX-V", 103.4, 141.6), ("TX-H", 103.4, 146.7)):
    t = pcbnew.PCB_TEXT(b)
    t.SetText(txt)
    t.SetLayer(pcbnew.F_SilkS)
    t.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
    t.SetTextSize(pcbnew.VECTOR2I(mm(0.8), mm(0.8)))
    t.SetTextThickness(mm(0.12))
    b.Add(t)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(sys.argv[1])
print("silk saved; now run tools/tx_pcb_stubs.py")
