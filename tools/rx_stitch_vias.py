"""GND stitching vias for the RX board.

A via goes only where the filled GND pour on F.Cu, In1 and B.Cu all cover it
with room to spare, so it never comes near foreign copper.  First a fence row
1 mm inside the board edge (about 2 mm pitch, following the rounded corners),
then a 3 mm grid over the rest, then a gap-fill pass for spots still
more than 2.4 mm from any GND via.  Keeps 1.5 mm from other vias and holes and
4 mm from the M3 hole centres.
Usage:  python rx_stitch_vias.py <in.kicad_pcb> <out.kicad_pcb>
Close the PCB editor before writing back to the real board.
"""
import math
import sys

import pcbnew

MM = pcbnew.FromMM
VIA_D, VIA_DRILL = 0.6, 0.3
INSET = 0.35            # extra margin inside the pour beyond the via radius
MIN_PITCH = 1.5         # to any other via / plated hole
HOLE_KEEP = 4.0         # from M3 hole centres (standoff and screw head)
EDGE_IN, EDGE_PITCH = 1.0, 2.0
GRID = 3.0
GAP = 2.4               # gap-fill pass: add a via where none is within this


def main(src, dst):
    b = pcbnew.LoadBoard(src)
    gnd = b.FindNet("GND")
    layers = (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.B_Cu)
    pour = {}
    for z in b.Zones():
        if z.GetNetCode() != gnd.GetNetCode():
            continue
        for l in z.GetLayerSet().Seq():
            if l in layers:
                p = z.GetFilledPolysList(l).CloneDropTriangulation()
                p.Unfracture()      # fill is stored fractured; deflating the slits cuts stripes
                p.Deflate(MM(VIA_D / 2 + INSET), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.01))
                pour[l] = p
    assert set(pour) == set(layers), "missing a GND pour layer"

    holes = [v.GetPosition() for v in b.GetTracks() if v.Type() == pcbnew.PCB_VIA_T]
    holes += [p.GetPosition() for f in b.GetFootprints() for p in f.Pads()
              if p.GetDrillSize().x > 0]
    m3 = [f.GetPosition() for f in b.GetFootprints() if f.GetReference().startswith("H")]
    placed = []

    def ok(x, y):
        p = pcbnew.VECTOR2I(MM(x), MM(y))
        if any(math.hypot(p.x - q.x, p.y - q.y) < MM(MIN_PITCH) for q in holes):
            return None
        if any(math.hypot(p.x - q.x, p.y - q.y) < MM(HOLE_KEEP) for q in m3):
            return None
        if not all(pour[l].Contains(p) for l in layers):
            return None
        return p

    def place(x, y):
        p = ok(x, y)
        if p is None:
            return False
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(p)
        v.SetWidth(MM(VIA_D)); v.SetDrill(MM(VIA_DRILL))
        v.SetNet(gnd)
        b.Add(v)
        holes.append(p)
        placed.append(p)
        return True

    # fence path: offset outline, sampled every EDGE_PITCH
    bb = b.GetBoardEdgesBoundingBox()
    x0, y0 = pcbnew.ToMM(bb.GetX()) + 0.05, pcbnew.ToMM(bb.GetY()) + 0.05
    x1, y1 = pcbnew.ToMM(bb.GetRight()) - 0.05, pcbnew.ToMM(bb.GetBottom()) - 0.05
    r = 3.0 - EDGE_IN
    xa, ya, xb, yb = x0 + EDGE_IN, y0 + EDGE_IN, x1 - EDGE_IN, y1 - EDGE_IN
    path = []
    corners = [(xa + r, ya + r, 180), (xb - r, ya + r, 270), (xb - r, yb - r, 0), (xa + r, yb - r, 90)]
    for i, (cx, cy, a0) in enumerate(corners):
        for k in range(0, 91, 5):
            a = math.radians(a0 + k)
            path.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    path.append(path[0])
    pts, carry = [], 0.0
    for (ax, ay), (bx, by) in zip(path, path[1:]):
        L = math.hypot(bx - ax, by - ay)
        s = carry
        while s < L:
            pts.append((ax + (bx - ax) * s / L, ay + (by - ay) * s / L))
            s += EDGE_PITCH
        carry = s - L
    edge_n = sum(place(x, y) for x, y in pts)

    grid_n = 0
    gx = x0 + 1.5
    while gx < x1:
        gy = y0 + 1.5
        while gy < y1:
            grid_n += place(gx, gy)
            gy += GRID
        gx += GRID

    # gap fill: wherever pour is still more than GAP from any GND via
    gvias = [v.GetPosition() for v in b.GetTracks()
             if v.Type() == pcbnew.PCB_VIA_T and v.GetNetCode() == gnd.GetNetCode()]
    gvias += [p.GetPosition() for f in b.GetFootprints() for p in f.Pads()
              if p.GetNetCode() == gnd.GetNetCode() and p.GetDrillSize().x > 0]
    gap_n = 0
    gx = x0 + 0.5
    while gx < x1:
        gy = y0 + 0.5
        while gy < y1:
            q = pcbnew.VECTOR2I(MM(gx), MM(gy))
            if all(math.hypot(q.x - g.x, q.y - g.y) > MM(GAP) for g in gvias) and place(gx, gy):
                gvias.append(q)
                gap_n += 1
            gy += 0.5
        gx += 0.5

    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.Save(dst)
    print(f"added {edge_n} edge-fence + {grid_n} grid + {gap_n} gap-fill vias = {len(placed)}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
