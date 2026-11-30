"""Dual-RX board finishing after routing: drop dangling track stubs, SMA labels and board title on the silk.
KiCad python, PCB editor closed. Then: rx_stitch_vias.py, DRC, place_rx_silk.py (see DETAILED_DESIGN.md 8).

    kicad-cli pcb drc --format json --severity-all -o drc.json RX_board/RX_board.kicad_pcb
    "C:/Program Files/KiCad/10.0/bin/python.exe" tools/rxp_finalize.py RX_board/RX_board.kicad_pcb drc.json
"""
import sys

import pcbnew

mm = pcbnew.FromMM
LABELS = [("DAC I", 107.6, 110.2), ("LO IN", 106.8, 122.9), ("DAC Q", 106.8, 132.5), ("12V BENCH", 108.0, 140.4),
          ("RX-H", 189.2, 116.2), ("CAL IN", 186.8, 103.6), ("RX-V", 186.8, 140.4),
          ("IF-H", 173.2, 103.4), ("IF-V", 167.4, 158.2)]


def dangling(b, drc_json):
    """Tracks that KiCad's own DRC reports as dangling (kicad-cli pcb drc --format json)."""
    import json
    ids = {i["uuid"] for v in json.load(open(drc_json))["violations"] if v["type"] == "track_dangling"
           for i in v["items"]}
    return [t for t in b.GetTracks() if t.m_Uuid.AsString() in ids]


def main(pcb, drc_json):
    b = pcbnew.LoadBoard(pcb)
    for ref in ("J2", "J3", "J4", "J5", "J6", "J10", "J11", "J12", "J1"):
        b.FindFootprintByReference(ref).Reference().SetVisible(False)
    old = [d for d in b.GetDrawings() if d.GetClass() == "PCB_TEXT" and d.GetLayer() == pcbnew.F_SilkS]
    dead = dangling(b, drc_json)
    for txt, x, y in LABELS + [("L-BAND DUAL RX  rev 0.1", 181.0, 113.0)]:
        t = pcbnew.PCB_TEXT(b)
        t.SetText(txt)
        t.SetLayer(pcbnew.F_SilkS)
        t.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
        s = 1.0 if txt.startswith("L-BAND") else 0.8
        t.SetTextSize(pcbnew.VECTOR2I(mm(s), mm(s)))
        t.SetTextThickness(mm(0.15 if s == 1.0 else 0.12))
        b.Add(t)
    for t in old + dead:              # removals last (KiCad 10: wrappers break after Remove); rerun-safe
        b.Remove(t)
    b.Save(pcb)
    print(f"labels placed, {len(dead)} dangling track(s) removed")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
