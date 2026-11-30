"""Make the J7/J8/J9 stack sockets match the Samtec ESQ parts on one board.

    "C:/Program Files/KiCad/10.0/bin/python.exe" tools/stack_sockets.py <in.kicad_pcb> <out.kicad_pcb> RX|TX|POWER

- Pad drill 1.0 -> 1.1 mm: ESQ tails are 0.64 mm square posts (diagonal 0.905 mm) that pass through the
  board into the next socket; 1.0 mm minus JLC's -0.08 mm finished-hole tolerance is too tight.
- 3D: an extra model per socket = ESQ body block at the real height (tools/make_esq_models.py; KiCad's
  STEP export ignores model scaling, so the generic PinSocket model stays at scale 1 and shows the pins).
Bodies: power E1/E2 ESQ-113-34 16.13 mm, power J7 ESQ-104-13 11.05 mm; TX/RX Samtec SSQ 8.51 mm (generic model).
"""
import sys

import pcbnew

MM = pcbnew.FromMM
DRILL = 1.1
GENERIC_BODY = 8.5
LIB3D = "${KIPRJMOD}/../lib/LBand_Radar.3dshapes/"
BODY = {"POWER": {"J8": 16.13, "J9": 16.13, "J7": 11.05},
        "TX": {"J8": 8.51, "J9": 8.51, "J7": 8.51},      # Samtec SSQ-1xx-03 (tails trimmed to ~5 mm)
        "RX": {"J8": 8.51, "J9": 8.51, "J7": 8.51}}      # Samtec SSQ-1xx-01
MODEL = {("J8", 16.13): "Samtec_ESQ-113-34-G-D_B16.13.step", ("J9", 16.13): "Samtec_ESQ-113-34-G-D_B16.13.step",
         ("J8", 11.05): "Samtec_ESQ-113-xx-G-D_B11.05.step", ("J9", 11.05): "Samtec_ESQ-113-xx-G-D_B11.05.step",
         ("J7", 11.05): "Samtec_ESQ-104-xx-G-S_B11.05.step"}


def main(src, dst, board):
    b = pcbnew.LoadBoard(src)
    for ref, body in BODY[board].items():
        f = b.FindFootprintByReference(ref)
        for p in f.Pads():
            p.SetDrillSize(pcbnew.VECTOR2I(MM(DRILL), MM(DRILL)))
        models = f.Models()
        for m in models:
            m.m_Scale.z = 1.0
        if (ref, body) not in MODEL:                # SSQ: the generic 8.5 mm model is the real height
            print(f"{ref}: drill {DRILL} mm, generic 8.5 mm model")
            continue
        path = LIB3D + MODEL[(ref, body)]
        if not any(m.m_Filename == path for m in models):
            m = pcbnew.FP_3DMODEL()
            m.m_Filename = path
            models.append(m)
        print(f"{ref}: drill {DRILL} mm, body model {MODEL[(ref, body)]}")
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.Save(dst)


if __name__ == "__main__":
    main(*sys.argv[1:4])
