"""Move vias out of small SMD pads (solder wicks down an open via-in-pad).

    "C:/Program Files/KiCad/10.0/bin/python.exe" tools/fix_via_in_pad.py <in.kicad_pcb> <out.kicad_pcb> [keep_mm]

A via counts as "in pad" when its drill comes within KEEP mm of an SMD pad of area < AREA_MAX
(large pads - exposed pads, SMA grounds, 1210/SMB/SMA-diode pads - may keep their vias; so may
footprints in ALLOW, e.g. the PHA-1H+ tab where Mini-Circuits asks for vias). Each such via is
moved to the nearest spot (8 directions, 0.05 mm steps) where its drill is KEEP away from every
SMD pad and its copper clears all other-net copper on F.Cu/B.Cu by CLR; the old via position is
joined to the new one with a short track on the pad's layer, and tracks on other layers that
ended on the via are re-pointed. Unfixable vias are reported. Zones are refilled.
"""
import math
import sys

import pcbnew

MM, T = pcbnew.FromMM, pcbnew.ToMM
AREA_MAX = 2.0          # mm^2
KEEP = float(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3][0].isdigit() else 0.15   # drill edge -> pad copper
CLR = 0.27              # copper clearance to other nets (RF_50 class needs 0.25)
EDGE = 0.5
ALLOW = {"U2"} if "TX_board" in sys.argv[1] else set()
STUB_W = 0.25
SHRINK = "--shrink" in sys.argv


def main(src, dst):
    b = pcbnew.LoadBoard(src)
    smd = [p for f in b.GetFootprints() for p in f.Pads()
           if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD and p.GetNumber() and p.IsOnCopperLayer()]
    allpads = [p for f in b.GetFootprints() for p in f.Pads()]
    layers = (pcbnew.F_Cu, pcbnew.B_Cu)
    edges = b.GetBoardEdgesBoundingBox()
    outline = pcbnew.SHAPE_POLY_SET()
    b.GetBoardPolygonOutlines(outline, False)

    def pshape(p):
        return p.GetEffectivePolygon(pcbnew.F_Cu if p.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu)

    def pad_dist(p, pt):
        sh = pshape(p)
        return 0.0 if sh.Contains(pt) else T(math.sqrt(sh.SquaredDistance(pt)))

    def small(p):
        s = p.GetSize()
        return T(s.x) * T(s.y) < AREA_MAX and p.GetParentFootprint().GetReference() not in ALLOW

    def offending(v):
        dr = T(v.GetDrillValue()) / 2
        return [p for p in smd if small(p) and pad_dist(p, v.GetPosition()) < dr + KEEP]

    def clear_point(v, pt, ignore):
        """via copper at pt clears other-net copper, drill clears all SMD pads, inside board."""
        r = T(v.GetWidth(pcbnew.F_Cu)) / 2
        dr = T(v.GetDrillValue()) / 2
        if not outline.Contains(pt):
            return False
        for dx, dy in ((EDGE, 0), (-EDGE, 0), (0, EDGE), (0, -EDGE)):     # edge clearance (DRC re-checks)
            if not outline.Contains(pcbnew.VECTOR2I(pt.x + MM(dx), pt.y + MM(dy))):
                return False
        circ = pcbnew.SHAPE_CIRCLE(pt, MM(r))
        for p in smd:
            if pad_dist(p, pt) < dr + KEEP:
                return False
        for p in allpads:
            if p.GetNetCode() == v.GetNetCode():
                continue
            for L in layers:
                if p.IsOnLayer(L) and p.GetEffectiveShape(L).Collide(circ, MM(CLR)):
                    return False
            if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH and pad_dist(p, pt) < r + 0.3:
                return False
        for t in b.GetTracks():
            if t is v:
                continue
            if t.GetClass() == "PCB_VIA" and T((t.GetPosition() - pt).EuclideanNorm()) < 0.65:   # hole to hole
                return False
            if t in ignore or t.GetNetCode() == v.GetNetCode():
                continue
            if t.GetClass() == "PCB_VIA":
                if T((t.GetPosition() - pt).EuclideanNorm()) < r + T(t.GetWidth(pcbnew.F_Cu)) / 2 + CLR:
                    return False
                continue
            if t.GetLayer() in layers and t.GetEffectiveShape(t.GetLayer()).Collide(circ, MM(CLR)):
                return False
        return True

    def clear_seg(a, c, layer, net, w, ignore):
        seg = pcbnew.SHAPE_SEGMENT(a, c, MM(w))
        for p in allpads:
            if p.GetNetCode() != net and p.IsOnLayer(layer) and p.GetEffectiveShape(layer).Collide(seg, MM(CLR)):
                return False
        for t in b.GetTracks():
            if t in ignore or t.GetNetCode() == net:
                continue
            if t.GetClass() == "PCB_VIA":
                if t.GetEffectiveShape(layer).Collide(seg, MM(CLR)):
                    return False
            elif t.GetLayer() == layer and t.GetEffectiveShape(layer).Collide(seg, MM(CLR)):
                return False
        return True

    vias = [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA"]
    moved, failed = 0, []
    for v in vias:
        bad = offending(v)
        if not bad:
            continue
        old = v.GetPosition()
        pad = bad[0]
        plyr = pcbnew.F_Cu if pad.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu
        attached = [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and t.GetNetCode() == v.GetNetCode()
                    and (t.GetStart() == old or t.GetEnd() == old)]
        pc = pad.GetPosition()
        base = math.atan2(T(old.y - pc.y), T(old.x - pc.x)) if (old - pc).EuclideanNorm() > MM(0.01) else 0.0
        best = None
        for step in range(1, 41):                     # up to 2.0 mm
            d = 0.05 * step
            for k in (0, 1, -1, 2, -2, 3, -3, 4):
                ang = base + k * math.pi / 4
                pt = pcbnew.VECTOR2I(old.x + MM(d * math.cos(ang)), old.y + MM(d * math.sin(ang)))
                if not clear_point(v, pt, attached):
                    continue
                if not clear_seg(old, pt, plyr, v.GetNetCode(), STUB_W, attached + [v]):
                    continue
                other = [t for t in attached if t.GetLayer() != plyr]
                ok = True
                for t in other:
                    a = t.GetEnd() if t.GetStart() == old else t.GetStart()
                    if not clear_seg(a, pt, t.GetLayer(), v.GetNetCode(), T(t.GetWidth()), attached + [v]):
                        ok = False
                        break
                if ok:
                    best = pt
                    break
            if best is not None:
                break
        ref = f"{pad.GetParentFootprint().GetReference()}.{pad.GetNumber()} ({v.GetNetname()})"
        if best is None and SHRINK and T(v.GetWidth(pcbnew.F_Cu)) > 0.46:
            ow, od = v.GetWidth(pcbnew.F_Cu), v.GetDrillValue()
            v.SetWidth(MM(0.45)); v.SetDrill(MM(0.2))            # JLC 4-layer minimum
            grid = sorted(((i * 0.05, j * 0.05) for i in range(-30, 31) for j in range(-30, 31) if i or j),
                          key=lambda q: q[0] ** 2 + q[1] ** 2)
            for gx, gy in grid:
                if True:
                    pt = pcbnew.VECTOR2I(old.x + MM(gx), old.y + MM(gy))
                    if not clear_point(v, pt, attached) or not clear_seg(old, pt, plyr, v.GetNetCode(), 0.2, attached + [v]):
                        continue
                    if all(clear_seg(t.GetEnd() if t.GetStart() == old else t.GetStart(), pt, t.GetLayer(),
                                     v.GetNetCode(), T(t.GetWidth()), attached + [v])
                           for t in attached if t.GetLayer() != plyr):
                        best = pt
                        break
            if best is None:
                v.SetWidth(ow); v.SetDrill(od)
            else:
                print(f"  (via shrunk to 0.45/0.2 at {ref})")
        if best is None:
            failed.append(ref)
            continue
        for t in attached:
            if t.GetLayer() != plyr:
                if t.GetStart() == old:
                    t.SetStart(best)
                else:
                    t.SetEnd(best)
        v.SetPosition(best)
        st = pcbnew.PCB_TRACK(b)
        st.SetStart(old); st.SetEnd(best); st.SetWidth(MM(STUB_W)); st.SetLayer(plyr); st.SetNet(v.GetNet())
        b.Add(st)
        moved += 1
        print(f"moved via at {ref}: {T((best - old).EuclideanNorm()):.2f} mm")
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.Save(dst)
    print(f"{moved} vias moved; not fixable: {failed}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
