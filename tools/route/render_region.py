"""Draw a zoomed region of a board (pads, courtyards, tracks, vias, refs) to PNG.

    "C:/Program Files/KiCad/10.0/bin/python.exe" tools/route/render_region.py dump board.kicad_pcb geom.json
    python tools/route/render_region.py draw geom.json out.png x0 y0 x1 y1 [px_per_mm]

Step 1 runs in KiCad's python, step 2 in the system python (PIL).
Colours: F.Cu pads red, B-side pads blue, F tracks orange, B tracks cyan, vias grey,
courtyards green outlines, reference text black.
"""
import json
import sys


def dump(pcb, out):
    import pcbnew
    b = pcbnew.LoadBoard(pcb)
    mm = pcbnew.ToMM
    pads, crt, refs, tracks, vias = [], [], [], [], []
    for fp in b.GetFootprints():
        side = "B" if fp.IsFlipped() else "F"
        for p in fp.Pads():
            poly = p.GetEffectivePolygon(pcbnew.F_Cu if p.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu)
            pts = []
            for i in range(poly.OutlineCount()):
                ol = poly.Outline(i)
                pts.append([(mm(ol.CPoint(k).x), mm(ol.CPoint(k).y)) for k in range(ol.PointCount())])
            pads.append(dict(net=p.GetNetname(), f=p.IsOnLayer(pcbnew.F_Cu), b=p.IsOnLayer(pcbnew.B_Cu),
                             th=p.GetDrillSize().x > 0, poly=pts))
        c = fp.GetCourtyard(pcbnew.B_CrtYd if side == "B" else pcbnew.F_CrtYd)
        for i in range(c.OutlineCount()):
            ol = c.Outline(i)
            crt.append(dict(side=side, pts=[(mm(ol.CPoint(k).x), mm(ol.CPoint(k).y)) for k in range(ol.PointCount())]))
        pos = fp.GetPosition()
        refs.append(dict(ref=fp.GetReference(), x=mm(pos.x), y=mm(pos.y), side=side))
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T:
            vias.append(dict(x=mm(t.GetPosition().x), y=mm(t.GetPosition().y), d=mm(t.GetWidth(pcbnew.F_Cu))))
        elif t.Type() == pcbnew.PCB_ARC_T:         # arcs as short chords through start / mid / end
            import math
            a, m, e = t.GetStart(), t.GetMid(), t.GetEnd()
            pts = [(mm(a.x), mm(a.y)), (mm(m.x), mm(m.y)), (mm(e.x), mm(e.y))]
            (ax, ay), (bx, by), (cx, cy) = pts
            dd = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
            if abs(dd) < 1e-9:
                seq = pts
            else:
                ux = ((ax*ax+ay*ay)*(by-cy)+(bx*bx+by*by)*(cy-ay)+(cx*cx+cy*cy)*(ay-by))/dd
                uy = ((ax*ax+ay*ay)*(cx-bx)+(bx*bx+by*by)*(ax-cx)+(cx*cx+cy*cy)*(bx-ax))/dd
                r = math.hypot(ax-ux, ay-uy)
                a0, a1, am = (math.atan2(q[1]-uy, q[0]-ux) for q in (pts[0], pts[2], pts[1]))
                span = (a1 - a0) % (2 * math.pi)
                if (am - a0) % (2 * math.pi) > span:
                    span -= 2 * math.pi
                seq = [(ux + r * math.cos(a0 + span * k / 12), uy + r * math.sin(a0 + span * k / 12)) for k in range(13)]
            for (x1, y1), (x2, y2) in zip(seq, seq[1:]):
                tracks.append(dict(l=t.GetLayerName(), x1=x1, y1=y1, x2=x2, y2=y2, w=mm(t.GetWidth())))
        else:
            tracks.append(dict(l=t.GetLayerName(), x1=mm(t.GetStart().x), y1=mm(t.GetStart().y),
                               x2=mm(t.GetEnd().x), y2=mm(t.GetEnd().y), w=mm(t.GetWidth())))
    json.dump(dict(pads=pads, crt=crt, refs=refs, tracks=tracks, vias=vias), open(out, "w"))


def draw(geom, out, x0, y0, x1, y1, s=40):
    from PIL import Image, ImageDraw, ImageFont
    g = json.load(open(geom))
    x0, y0, x1, y1, s = map(float, (x0, y0, x1, y1, s))
    W, H = int((x1 - x0) * s), int((y1 - y0) * s)
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im, "RGBA")
    P = lambda x, y: ((x - x0) * s, (y - y0) * s)
    for t in g["tracks"]:
        col = (255, 150, 0, 200) if t["l"] == "F.Cu" else (0, 190, 220, 160)
        d.line([P(t["x1"], t["y1"]), P(t["x2"], t["y2"])], fill=col, width=max(1, int(t["w"] * s)))
    for p in g["pads"]:
        col = (220, 0, 0, 170) if p["f"] else (0, 0, 220, 120)
        for poly in p["poly"]:
            if len(poly) > 2:
                d.polygon([P(*q) for q in poly], fill=col)
    for v in g["vias"]:
        r = v["d"] / 2 * s
        cx, cy = P(v["x"], v["y"])
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(120, 120, 120, 220))
    for c in g["crt"]:
        if len(c["pts"]) > 2:
            col = (0, 160, 0) if c["side"] == "F" else (150, 0, 150)
            d.line([P(*q) for q in c["pts"]] + [P(*c["pts"][0])], fill=col, width=1)
    try:
        font = ImageFont.truetype("arial.ttf", max(9, int(s / 5)))
    except OSError:
        font = ImageFont.load_default()
    for r in g["refs"]:
        if x0 <= r["x"] <= x1 and y0 <= r["y"] <= y1:
            d.text(P(r["x"], r["y"]), r["ref"], fill=(0, 0, 0), font=font, anchor="mm")
    # 1 mm grid ticks
    for gx in range(int(x0), int(x1) + 1):
        d.line([P(gx, y0), P(gx, y0 + 0.4)], fill=(0, 0, 0))
        if gx % 5 == 0:
            d.text(P(gx, y0 + 0.5), str(gx), fill=(0, 0, 0), font=font)
    for gy in range(int(y0), int(y1) + 1):
        d.line([P(x0, gy), P(x0 + 0.4, gy)], fill=(0, 0, 0))
        if gy % 5 == 0:
            d.text(P(x0 + 0.5, gy), str(gy), fill=(0, 0, 0), font=font)
    im.save(out)


if __name__ == "__main__":
    if sys.argv[1] == "dump":
        dump(sys.argv[2], sys.argv[3])
    else:
        draw(*sys.argv[2:])
