"""Export pads + existing tracks / vias of a board for route_tx_pol.py (KiCad python).

    "C:/Program Files/KiCad/10.0/bin/python.exe" tools/route/export_geom_tx.py board.kicad_pcb geom.json
"""
import json
import sys

import pcbnew

b = pcbnew.LoadBoard(sys.argv[1])
mm = pcbnew.ToMM
pads = []
for fp in b.GetFootprints():
    fpos = fp.GetPosition()
    for p in fp.Pads():
        lset = p.GetLayerSet()
        layers = [n for n, L in (("F", pcbnew.F_Cu), ("B", pcbnew.B_Cu)) if lset.Contains(L)]
        if not layers:
            continue
        L0 = pcbnew.F_Cu if "F" in layers else pcbnew.B_Cu
        sz, shape = p.GetSize(L0), p.GetShape(L0)
        px, py, ang, w, h = mm(p.GetPosition().x), mm(p.GetPosition().y), p.GetOrientationDegrees(), mm(sz.x), mm(sz.y)
        if shape == pcbnew.PAD_SHAPE_CUSTOM:
            bb = p.GetBoundingBox()
            px, py, ang, w, h = mm(bb.GetCenter().x), mm(bb.GetCenter().y), 0.0, mm(bb.GetWidth()), mm(bb.GetHeight())
        th = p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH)
        pads.append(dict(ref=fp.GetReference(), num=p.GetNumber(), net=p.GetNetname(), x=px, y=py, ang=ang, w=w, h=h,
                         round=shape in (pcbnew.PAD_SHAPE_CIRCLE, pcbnew.PAD_SHAPE_OVAL), layers=layers, th=th,
                         drill=mm(p.GetDrillSize().x) if th else 0.0,
                         fx=mm(fpos.x), fy=mm(fpos.y)))
tracks, vias = [], []
for t in b.GetTracks():
    if t.GetClass() == "PCB_VIA":
        vias.append(dict(net=t.GetNetname(), x=mm(t.GetPosition().x), y=mm(t.GetPosition().y),
                         d=mm(t.GetWidth(pcbnew.F_Cu)), drill=mm(t.GetDrillValue()), id=str(t.m_Uuid.AsString())))
    else:
        L = {pcbnew.F_Cu: "F", pcbnew.B_Cu: "B"}.get(t.GetLayer())
        if L is None:
            continue
        tracks.append(dict(net=t.GetNetname(), layer=L, x1=mm(t.GetStart().x), y1=mm(t.GetStart().y),
                           x2=mm(t.GetEnd().x), y2=mm(t.GetEnd().y), w=mm(t.GetWidth())))
bb = b.GetBoardEdgesBoundingBox()
json.dump(dict(board=[mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom())],
               pads=pads, tracks=tracks, vias=vias), open(sys.argv[2], "w"), indent=0)
print(len(pads), "pads", len(tracks), "tracks", len(vias), "vias")
