"""Export pad geometry + nets of a board for the router (KiCad python).

    export_geom.py geom.json [board.kicad_pcb]   (default: RX_board)
"""
import json
import sys
from pathlib import Path
import pcbnew

PCB = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).resolve().parents[2] / "RX_board" / "RX_board.kicad_pcb"
OUT = Path(sys.argv[1])

b = pcbnew.LoadBoard(str(PCB))
mm = pcbnew.ToMM
pads = []
for fp in b.GetFootprints():
    fpos = fp.GetPosition()
    for p in fp.Pads():
        lset = p.GetLayerSet()
        layers = [n for n, L in (("F", pcbnew.F_Cu), ("B", pcbnew.B_Cu)) if lset.Contains(L)]
        if not layers:
            continue
        sz = p.GetSize(pcbnew.F_Cu if "F" in layers else pcbnew.B_Cu)
        shape = p.GetShape(pcbnew.F_Cu if "F" in layers else pcbnew.B_Cu)
        px, py, ang, w, h = mm(p.GetPosition().x), mm(p.GetPosition().y), p.GetOrientationDegrees(), mm(sz.x), mm(sz.y)
        if shape == pcbnew.PAD_SHAPE_CUSTOM:      # e.g. SOT-89 tab: use the full outline's box
            bb = p.GetBoundingBox()
            px, py, ang = mm(bb.GetCenter().x), mm(bb.GetCenter().y), 0.0
            w, h = mm(bb.GetWidth()), mm(bb.GetHeight())
        pads.append(dict(
            ref=fp.GetReference(), num=p.GetNumber(), net=p.GetNetname(),
            x=px, y=py, ang=ang, w=w, h=h,
            round=shape in (pcbnew.PAD_SHAPE_CIRCLE, pcbnew.PAD_SHAPE_OVAL),
            layers=layers, th=p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH),
            drill=mm(p.GetDrillSize().x) if p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH) else 0,
            fx=mm(fpos.x), fy=mm(fpos.y)))
bb = b.GetBoardEdgesBoundingBox()
json.dump(dict(board=[mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom())], pads=pads),
          open(OUT, "w"), indent=0)
print(len(pads), "pads")
