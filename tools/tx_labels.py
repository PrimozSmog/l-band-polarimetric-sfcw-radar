"""TX board function labels on F.Silkscreen, each at the nearest clean spot to its anchor
(same search as rx_j7_flip_labels.py).  Run after place_rx_silk.py.

    "C:/Program Files/KiCad/10.0/bin/python.exe" tools/tx_labels.py <in.kicad_pcb> <out.kicad_pcb>
"""
import sys

import pcbnew

import rx_j7_flip_labels as base

base.LABELS = [
    ("TX OUT", (107.5, 134.0), 1.0, 0),
    ("LO OUT", (107.5, 113.8), 1.0, 0),
    ("+12V", (161.0, 140.0), 1.0, 0),
    ("GND", (161.0, 145.3), 1.0, 0),
    ("PWR", (187.6, 126.6), 1.0, 0),
    ("TX ON", (121.4, 146.7), 1.0, 0),
    ("L-BAND TX  rev 0.1", (172.0, 104.5), 1.5, 0),
]




def base_main_labels(path):
    b = pcbnew.LoadBoard(path)
    MM = pcbnew.FromMM
    edge = b.GetBoardEdgesBoundingBox()
    edge.Inflate(-base.EDGE)
    pads = [p for f in b.GetFootprints() for p in f.Pads()
            if p.IsOnLayer(pcbnew.F_Cu) or p.IsOnLayer(pcbnew.F_Mask)]
    silk = [g for f in b.GetFootprints() for g in f.GraphicalItems() if g.GetLayer() == pcbnew.F_SilkS]
    silk += [d for d in b.GetDrawings() if d.GetLayer() == pcbnew.F_SilkS]
    texts = [f.Reference().GetBoundingBox() for f in b.GetFootprints()
             if f.Reference().IsVisible() and f.Reference().GetLayer() == pcbnew.F_SilkS]
    holes = [f for f in b.GetFootprints() if f.GetReference().startswith("H")]
    vias = [t for t in b.GetTracks() if t.Type() == pcbnew.PCB_VIA_T]

    def clean(box):
        if not edge.Contains(box):
            return False
        big = pcbnew.BOX2I(box.GetPosition(), box.GetSize())
        big.Inflate(base.CLR)
        if any(p.HitTest(big, False, 0) for p in pads):
            return False
        if any(g.HitTest(big, False, 0) for g in silk):
            return False
        if any(h.GetBoundingBox(False).Intersects(big) for h in holes):
            return False
        return not any(t.Intersects(big) for t in texts)

    for txt, (ax, ay), h, ang in base.LABELS:
        t = pcbnew.PCB_TEXT(b)
        t.SetText(txt)
        t.SetLayer(pcbnew.F_SilkS)
        t.SetTextSize(pcbnew.VECTOR2I(MM(h), MM(h)))
        t.SetTextThickness(MM(0.15 if h <= 1 else 0.2))
        t.SetTextAngleDegrees(ang)
        best = None
        for r in range(0, 41):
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
    b.Save(path)


if __name__ == "__main__":
    import shutil
    shutil.copyfile(sys.argv[1], sys.argv[2]) if sys.argv[1] != sys.argv[2] else None
    base_main_labels(sys.argv[2])
