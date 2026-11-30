"""RX board: JP1 position labels (pin 1 = LDO, pin 3 = Red Pitaya 5 V) and a bench-only note at J5.

    "C:/Program Files/KiCad/10.0/bin/python.exe" tools/rx_jp1_labels.py <in.kicad_pcb> <out.kicad_pcb>

Labels go to the nearest clean spot (same search as tx_labels.py). In the stack set JP1 to 1-2 (LDO).
"""
import shutil
import sys

import pcbnew

import rx_j7_flip_labels as base
import tx_labels

base.LABELS = [
    ("JP1 1-2 LDO", (181.0, 134.2), 0.8, 0),   # in the stack: 1-2
    ("2-3 RP 5V", (181.0, 135.3), 0.8, 0),
    ("BENCH ONLY", (187.0, 138.4), 0.8, 0),   # under the existing "12V DC" at J5
]
OLD = ["LDO", "RP", "5V SRC"]

if __name__ == "__main__":
    src, dst = sys.argv[1:3]
    if src != dst:
        shutil.copy(src, dst)
    b = pcbnew.LoadBoard(dst)
    for d in list(b.GetDrawings()):          # idempotent: drop labels from an earlier run
        if d.GetClass() == "PCB_TEXT" and d.GetText() in [l[0] for l in base.LABELS] + OLD:
            b.Remove(d)
    b.Save(dst)
    tx_labels.base_main_labels(dst)
