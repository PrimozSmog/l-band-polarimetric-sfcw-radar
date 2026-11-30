"""Replace the corners of the RF tracks with tangent arcs (no sharp bends). KiCad python, PCB editor closed.

    "C:/Program Files/KiCad/10.0/bin/python.exe" tools/route/rf_fillet.py board.kicad_pcb [extra_nets.txt]

RF nets: net class RF_50, every net with a 0.38 mm track, plus the names in extra_nets.txt (one per line,
e.g. the 0.25 mm links at the QFN pins). A corner is filleted where exactly two straight tracks of the same
net, layer and width meet (no pad, via or third track there). Radius R_MAX, smaller where the segments are
short: the tangent length stays below half of each segment (a whole segment if it ends on a pad).
Edits only (no removals: KiCad 10 wrapper quirk); zones are refilled.
"""
import math
import sys
from collections import defaultdict

import pcbnew

R_MAX = 1.5        # mm
R_MIN = 0.25       # below this the corner is left as is
MM, TO = pcbnew.FromMM, pcbnew.ToMM


def main(pcb, extra=None):
    b = pcbnew.LoadBoard(pcb)
    names = set()
    if extra:
        names |= {l.strip() for l in open(extra, encoding="utf-8") if l.strip()}
    tracks = [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK"]
    for t in tracks:
        nc = t.GetNetClassName() if hasattr(t, "GetNetClassName") else ""
        if "RF_50" in nc or abs(TO(t.GetWidth()) - 0.38) < 0.005:
            names.add(t.GetNetname())
    names.discard("GND")
    vias = [(v.GetNetname(), TO(v.GetPosition().x), TO(v.GetPosition().y)) for v in b.GetTracks()
            if v.GetClass() == "PCB_VIA"]
    pads = [p for f in b.GetFootprints() for p in f.Pads()]

    def key(x, y):
        return (round(x, 3), round(y, 3))

    ends = defaultdict(list)                      # (net, layer, point) -> [(track, which end)]
    for t in tracks:
        n = t.GetNetname()
        if n not in names:
            continue
        for w, pt in (("s", t.GetStart()), ("e", t.GetEnd())):
            ends[(n, t.GetLayer(), key(TO(pt.x), TO(pt.y)))].append((t, w))

    def on_pad(net, layer, x, y):
        v = pcbnew.VECTOR2I(MM(x), MM(y))
        return any(p.GetNetname() == net and p.IsOnLayer(layer) and p.HitTest(v, 0) for p in pads)

    def on_via(net, x, y):
        return any(n == net and math.hypot(vx - x, vy - y) < 0.05 for n, vx, vy in vias)

    def seglen(t):
        return math.hypot(TO(t.GetEnd().x - t.GetStart().x), TO(t.GetEnd().y - t.GetStart().y))

    def far(t, w):
        p = t.GetEnd() if w == "s" else t.GetStart()
        return TO(p.x), TO(p.y)

    def free_end(t, w):
        """True if the far end of t ends on a pad (the tangent may use the whole segment there)."""
        x, y = far(t, w)
        return on_pad(t.GetNetname(), t.GetLayer(), x, y)

    plans = []
    for (net, layer, (x, y)), lst in ends.items():
        if len(lst) != 2:
            continue
        (ta, wa), (tb, wb) = lst
        if ta.GetWidth() != tb.GetWidth() or on_pad(net, layer, x, y) or on_via(net, x, y):
            continue
        ax, ay = far(ta, wa)
        bx, by = far(tb, wb)
        u1 = (x - ax, y - ay); u2 = (bx - x, by - y)
        l1, l2 = math.hypot(*u1), math.hypot(*u2)
        if l1 < 1e-6 or l2 < 1e-6:
            continue
        u1 = (u1[0] / l1, u1[1] / l1); u2 = (u2[0] / l2, u2[1] / l2)
        cosang = max(-1.0, min(1.0, u1[0] * u2[0] + u1[1] * u2[1]))
        theta = math.acos(cosang)                 # turn angle
        if theta < math.radians(2) or theta > math.radians(135):
            continue
        tmax = min(l1 * (0.98 if free_end(ta, wa) else 0.49), l2 * (0.98 if free_end(tb, wb) else 0.49))
        r = min(R_MAX, tmax / math.tan(theta / 2))
        if r < R_MIN:
            continue
        tl = r * math.tan(theta / 2)
        t1 = (x - u1[0] * tl, y - u1[1] * tl)
        t2 = (x + u2[0] * tl, y + u2[1] * tl)
        z = u1[0] * u2[1] - u1[1] * u2[0]
        n1 = (-u1[1], u1[0]) if z > 0 else (u1[1], -u1[0])
        c = (t1[0] + n1[0] * r, t1[1] + n1[1] * r)
        d = math.hypot(x - c[0], y - c[1])
        m = (c[0] + (x - c[0]) / d * r, c[1] + (y - c[1]) / d * r)
        plans.append((ta, wa, t1, tb, wb, t2, m, net, layer))

    for ta, wa, t1, tb, wb, t2, m, net, layer in plans:
        for t, w, p in ((ta, wa, t1), (tb, wb, t2)):
            v = pcbnew.VECTOR2I(MM(p[0]), MM(p[1]))
            t.SetStart(v) if w == "s" else t.SetEnd(v)
        a = pcbnew.PCB_ARC(b)
        a.SetStart(pcbnew.VECTOR2I(MM(t1[0]), MM(t1[1])))
        a.SetMid(pcbnew.VECTOR2I(MM(m[0]), MM(m[1])))
        a.SetEnd(pcbnew.VECTOR2I(MM(t2[0]), MM(t2[1])))
        a.SetWidth(ta.GetWidth())
        a.SetLayer(layer)
        a.SetNet(ta.GetNet())
        b.Add(a)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.Save(pcb)
    print(f"{len(plans)} RF corners filleted on {len(names)} nets")


if __name__ == "__main__":
    main(*sys.argv[1:3])
