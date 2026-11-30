"""Move RX board reference designators off pads and other silkscreen.

Usage:  python place_rx_silk.py <in.kicad_pcb> <out.kicad_pcb> <drc.json>
Only the references named in the DRC report (silk_overlap / silk_over_copper /
text_height)
are moved; every other silkscreen item is treated as fixed.  For each one,
candidate spots around the part are tried (sides, corners and edge-aligned
spots, 0 / 90 deg, 1.0 or 0.8 mm text); the cheapest clean spot wins.  Refs with no clean
spot within 5 mm are hidden and listed.  Close the PCB editor before writing
back to the real board.
"""
import json
import re
import sys

import pcbnew

MM = pcbnew.FromMM
CLR = MM(0.15)          # silk-to-pad and silk-to-silk clearance
EDGE = MM(0.4)          # keep text this far inside the outline
SIZES = [(1.0, 0.15), (0.8, 0.15)]


def main(src, dst, drc_json):
    b = pcbnew.LoadBoard(src)
    viol = json.load(open(drc_json))["violations"]
    names = set()
    for v in viol:
        if v["type"] not in ("silk_overlap", "silk_over_copper", "text_height"):
            continue
        for it in v["items"]:
            m = re.match(r"Reference field of (\S+)", it["description"])
            if m:
                names.add(m.group(1))

    edge = b.GetBoardEdgesBoundingBox()
    edge.Inflate(-EDGE)

    fps = {f.GetReference(): f for f in b.GetFootprints()}
    pads = [p for f in fps.values() for p in f.Pads()
            if p.IsOnLayer(pcbnew.F_Cu) or p.IsOnLayer(pcbnew.F_Mask)]
    silk = [g for f in fps.values() for g in f.GraphicalItems()
            if g.GetLayer() == pcbnew.F_SilkS]
    silk += [d for d in b.GetDrawings() if d.GetLayer() == pcbnew.F_SilkS]
    fixed_txt = [fps[r].Reference().GetBoundingBox() for r in fps
                 if r not in names and fps[r].Reference().IsVisible()
                 and fps[r].Reference().GetLayer() == pcbnew.F_SilkS]
    crt = {r: f.GetCourtyard(pcbnew.F_CrtYd).BBox() for r, f in fps.items()
           if not f.IsFlipped()}

    def clean(box):
        if not edge.Contains(box):
            return False
        big = pcbnew.BOX2I(box.GetPosition(), box.GetSize())
        big.Inflate(CLR)
        if any(p.HitTest(big, False, 0) for p in pads):
            return False
        # HitTest misses a box lying entirely inside a big pad (exposed pads): check boxes too
        if any(p.GetBoundingBox().Contains(big.Centre()) for p in pads):
            return False
        if any(g.HitTest(big, False, 0) for g in silk):
            return False
        return not any(t.Intersects(big) for t in fixed_txt)

    def body_box(f):
        """Pads + own silkscreen: the area the text must stay outside."""
        bb = None
        for it in list(f.Pads()) + [g for g in f.GraphicalItems()
                                    if g.GetLayer() == pcbnew.F_SilkS]:
            ib = it.GetBoundingBox()
            if bb is None:
                bb = pcbnew.BOX2I(ib.GetPosition(), ib.GetSize())
            else:
                bb.Merge(ib)
        return bb

    moved, hidden = [], []
    # crowded parts first: fewer free spots, so they choose before others
    order = sorted(names, key=lambda r: body_box(fps[r]).GetArea())
    for ref in order:
        f = fps[ref]
        t = f.Reference()
        bb = body_box(f)
        c = bb.Centre()
        best = None
        for h, th in SIZES:
            t.SetTextSize(pcbnew.VECTOR2I(MM(h), MM(h)))
            t.SetTextThickness(MM(th))
            for ang in (0, 90):
                t.SetTextAngleDegrees(ang)
                t.SetPosition(c)
                tb = t.GetBoundingBox()
                hw, hh = tb.GetWidth() // 2, tb.GetHeight() // 2
                for step in range(0, 26):          # 0 .. 5 mm in 0.2 mm steps
                    g = CLR + MM(0.2) * step
                    xs = [bb.GetLeft() - g - hw, bb.GetLeft() + hw, c.x,
                          bb.GetRight() - hw, bb.GetRight() + g + hw]
                    ys = [bb.GetTop() - g - hh, bb.GetTop() + hh, c.y,
                          bb.GetBottom() - hh, bb.GetBottom() + g + hh]
                    for x in xs:
                        for y in ys:
                            if x == c.x and y == c.y:
                                continue
                            t.SetPosition(pcbnew.VECTOR2I(int(x), int(y)))
                            box = t.GetBoundingBox()
                            if not clean(box):
                                continue
                            # cost: distance, rotation, small text, sitting on
                            # another part's body
                            d = ((x - c.x) ** 2 + (y - c.y) ** 2) ** 0.5
                            cost = d + MM(0.5) * (ang != 0) + MM(0.7) * (h < 1)
                            cost += MM(1) * sum(1 for r2, cb in crt.items()
                                                if r2 != ref and cb.Intersects(box))
                            if best is None or cost < best[0]:
                                best = (cost, h, th, ang, x, y)
                    if best is not None and step >= 3:
                        break
        if best is None:
            t.SetVisible(False)
            hidden.append(ref)
            continue
        _, h, th, ang, x, y = best
        t.SetTextSize(pcbnew.VECTOR2I(MM(h), MM(h)))
        t.SetTextThickness(MM(th))
        t.SetTextAngleDegrees(ang)
        t.SetPosition(pcbnew.VECTOR2I(int(x), int(y)))
        fixed_txt.append(t.GetBoundingBox())
        moved.append(f"{ref}: ({pcbnew.ToMM(x):.2f}, {pcbnew.ToMM(y):.2f}) "
                     f"{ang} deg {h} mm")

    b.Save(dst)
    print(f"moved {len(moved)}, hidden {len(hidden)}")
    for m in moved:
        print("  " + m)
    if hidden:
        print("hidden:", " ".join(sorted(hidden)))


if __name__ == "__main__":
    main(*sys.argv[1:4])
