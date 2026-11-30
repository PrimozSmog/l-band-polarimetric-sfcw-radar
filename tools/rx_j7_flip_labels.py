"""RX board one-off edits (2026-11-24):
  - J7 (12 V stack socket) moved to the underside: it receives the TX board's tails.
  - J5 pad 3 (jack switch contact) -> GND, matching the schematic.
  - Function labels on F.Silkscreen, each at the nearest clean spot to its anchor.
  - Zones refilled.
Usage:  python rx_j7_flip_labels.py <in.kicad_pcb> <out.kicad_pcb>
Close the PCB editor before writing back to the real board.
"""
import sys

import pcbnew

MM = pcbnew.FromMM
CLR = MM(0.2)
EDGE = MM(0.4)

# text, anchor (x, y) in mm, height mm, angle
LABELS = [
    ("RF IN", (106.5, 125.5), 1.0, 0),
    ("Q OUT", (106.5, 113.5), 1.0, 0),
    ("I OUT", (106.5, 151.0), 1.0, 0),
    ("LO IN", (157.0, 153.0), 1.0, 0),
    ("+12V", (161.0, 139.0), 1.0, 0),
    ("GND", (161.0, 145.0), 1.0, 0),
    ("12V DC", (187.0, 137.0), 1.0, 0),
    ("L-BAND RX  rev 0.4", (170.0, 104.0), 1.5, 0),
]


def main(src, dst):
    b = pcbnew.LoadBoard(src)

    j7 = b.FindFootprintByReference("J7")
    before = {p.GetNumber(): p.GetPosition() for p in j7.Pads()}
    if not j7.IsFlipped():
        j7.Flip(j7.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    after = {p.GetNumber(): p.GetPosition() for p in j7.Pads()}
    assert before == after, "J7 pin positions changed on flip"

    j5 = b.FindFootprintByReference("J5")
    gnd = b.FindNet("GND")
    for p in j5.Pads():
        if p.GetNumber() == "3":
            p.SetNet(gnd)

    edge = b.GetBoardEdgesBoundingBox()
    edge.Inflate(-EDGE)
    pads = [p for f in b.GetFootprints() for p in f.Pads()
            if p.IsOnLayer(pcbnew.F_Cu) or p.IsOnLayer(pcbnew.F_Mask)]
    silk = [g for f in b.GetFootprints() for g in f.GraphicalItems()
            if g.GetLayer() == pcbnew.F_SilkS]
    silk += [d for d in b.GetDrawings() if d.GetLayer() == pcbnew.F_SilkS]
    texts = [f.Reference().GetBoundingBox() for f in b.GetFootprints()
             if f.Reference().IsVisible() and f.Reference().GetLayer() == pcbnew.F_SilkS]
    holes = [f for f in b.GetFootprints() if f.GetReference().startswith("H")]

    def clean(box):
        if not edge.Contains(box):
            return False
        big = pcbnew.BOX2I(box.GetPosition(), box.GetSize())
        big.Inflate(CLR)
        if any(p.HitTest(big, False, 0) for p in pads):
            return False
        if any(g.HitTest(big, False, 0) for g in silk):
            return False
        if any(h.GetBoundingBox(False).Intersects(big) for h in holes):
            return False
        return not any(t.Intersects(big) for t in texts)

    for txt, (ax, ay), h, ang in LABELS:
        t = pcbnew.PCB_TEXT(b)
        t.SetText(txt)
        t.SetLayer(pcbnew.F_SilkS)
        t.SetTextSize(pcbnew.VECTOR2I(MM(h), MM(h)))
        t.SetTextThickness(MM(0.15 if h <= 1 else 0.2))
        t.SetTextAngleDegrees(ang)
        best = None
        for r in range(0, 31):                 # rings of 0.25 mm up to 7.5 mm
            for dx in range(-r, r + 1):
                for dy in range(-r, r + 1):
                    if max(abs(dx), abs(dy)) != r:
                        continue
                    x, y = MM(ax + 0.25 * dx), MM(ay + 0.25 * dy)
                    t.SetPosition(pcbnew.VECTOR2I(x, y))
                    if clean(t.GetBoundingBox()):
                        d = (dx * dx + dy * dy) ** 0.5
                        if best is None or d < best[0]:
                            best = (d, x, y)
            if best is not None:
                break
        if best is None:
            print(f"no spot for {txt!r}")
            continue
        t.SetPosition(pcbnew.VECTOR2I(best[1], best[2]))
        b.Add(t)
        texts.append(t.GetBoundingBox())
        print(f"{txt!r}: ({pcbnew.ToMM(best[1]):.2f}, {pcbnew.ToMM(best[2]):.2f})")

    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.Save(dst)


if __name__ == "__main__":
    main(*sys.argv[1:3])
