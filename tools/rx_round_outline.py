"""Replace the RX board's rectangular outline with one with R = 3 mm corners.
On the right side the corner arcs are concentric with the M3 holes H3/H4.
Usage:  python rx_round_outline.py <in.kicad_pcb> <out.kicad_pcb>
"""
import sys

import pcbnew

MM = pcbnew.FromMM
R = 3.0


def main(src, dst):
    b = pcbnew.LoadBoard(src)
    rects = [d for d in b.GetDrawings()
             if d.GetLayer() == pcbnew.Edge_Cuts and d.GetShape() == pcbnew.SHAPE_T_RECT]
    assert len(rects) == 1, "expected one rectangular outline"
    rc = rects[0]
    w = rc.GetWidth()
    x0, y0 = pcbnew.ToMM(rc.GetStart().x), pcbnew.ToMM(rc.GetStart().y)
    x1, y1 = pcbnew.ToMM(rc.GetEnd().x), pcbnew.ToMM(rc.GetEnd().y)
    b.Remove(rc)

    def P(x, y):
        return pcbnew.VECTOR2I(MM(x), MM(y))

    def add(shape):
        shape.SetLayer(pcbnew.Edge_Cuts)
        shape.SetWidth(w)
        b.Add(shape)

    for a, c in [((x0 + R, y0), (x1 - R, y0)), ((x1, y0 + R), (x1, y1 - R)),
                 ((x1 - R, y1), (x0 + R, y1)), ((x0, y1 - R), (x0, y0 + R))]:
        s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(P(*a)); s.SetEnd(P(*c))
        add(s)
    # arc: start, mid, end (clockwise around the board)
    k = R * (1 - 2 ** -0.5)
    for st, mid, en in [((x0, y0 + R), (x0 + k, y0 + k), (x0 + R, y0)),
                        ((x1 - R, y0), (x1 - k, y0 + k), (x1, y0 + R)),
                        ((x1, y1 - R), (x1 - k, y1 - k), (x1 - R, y1)),
                        ((x0 + R, y1), (x0 + k, y1 - k), (x0, y1 - R))]:
        s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_ARC)
        s.SetArcGeometry(P(*st), P(*mid), P(*en))
        add(s)

    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.Save(dst)
    print(f"outline ({x0}, {y0})-({x1}, {y1}) now with R = {R} mm corners")


if __name__ == "__main__":
    main(*sys.argv[1:3])
