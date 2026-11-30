"""Power board function labels on F.Silkscreen, each at the nearest clean spot to its
anchor (same search as tx_labels.py).  Run after place_rx_silk.py.

    "C:/Program Files/KiCad/10.0/bin/python.exe" tools/power_labels.py <in.kicad_pcb> <out.kicad_pcb>
"""
import sys

import rx_j7_flip_labels as base
import tx_labels

base.LABELS = [
    ("+12V", (189.0, 138.6), 1.0, 0),            # J2 pin 1
    ("GND", (189.0, 146.6), 1.0, 0),             # J2 pin 2
    ("12V DC  centre +", (176.0, 126.0), 1.0, 0),  # J1
    ("+12V", (161.0, 137.4), 1.0, 0),            # J7
    ("GND", (161.0, 145.4), 1.0, 0),
    ("12V", (159.2, 142.6), 0.8, 0),             # D3
    ("5V", (154.8, 107.2), 0.8, 0),              # D5
    ("L-BAND POWER  rev 0.1", (104.6, 130.0), 1.2, 90),
    ("12 V IN, MAX 15 V", (108.2, 130.0), 1.0, 90),
    ("DO NOT ALSO POWER THE RP VIA USB", (110.6, 130.0), 0.9, 90),
]

REFS = {"C1": (165.4, 158.2)}

if __name__ == "__main__":
    src, dst = sys.argv[1:3]
    if src != dst:
        import shutil
        shutil.copy(src, dst)
    import pcbnew
    b = pcbnew.LoadBoard(dst)
    for ref, (x, y) in REFS.items():          # designators the generic mover put on the edge
        b.FindFootprintByReference(ref).Reference().SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
    b.Save(dst)
    tx_labels.base_main_labels(dst)
