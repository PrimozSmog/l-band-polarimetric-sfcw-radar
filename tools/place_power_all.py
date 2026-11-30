"""Place all power board footprints.  KiCad python, PCB editor closed.

    "C:/Program Files/KiCad/10.0/bin/python.exe" tools/place_power_all.py

Board (100,100)-(195,160), heatsink window = 45 deg diamond round (139.5, 130), x 117.6-161.4 (nothing there).
Everything sits on the right-hand frame (x 153-190), top side only; the underside holds
only the E1/E2 pass-through sockets.
  12 V in (bottom right): J1 jack (opening on the right edge, under the TX board notch
  x 179.5-195 / y 127.5-138.5) || J2 low-profile terminal -> F1 PTC -> Q1 (reverse) -> +12V
  +12V bus at x ~160.5 -> D2 TVS, C1 bulk, J7 (12 V up), LED, buck input
  buck (top right): U1, L1, C7-C10 -> F2 PTC -> +5V_RP along the top edge to E2 pin 1 (146.81, 103.33)
Height limit under the TX board ~8.5 mm (J1 ~11 mm pokes through the TX notch).
"""
from pathlib import Path
import pcbnew

PCB = Path(__file__).resolve().parent.parent / "POWER_board" / "POWER_board.kicad_pcb"

MECH = {  # ref: (x, y, angle, bottom)
    "J8": (146.81, 154.13, 90, True),   # E1 pin 1 (146.81, 154.13), pass-through socket
    "J9": (146.81, 103.33, 90, True),   # E2 pin 1 (146.81, 103.33), pass-through socket
    "J7": (164.0, 139.0, 180, True),   # 12 V stack socket on the underside (ESQ-104-13), pin 1 (164, 139), tails up to TX J7
    "H1": (108.0, 103.0, 0, False), "H2": (108.0, 157.0, 0, False),
    "H3": (192.0, 103.0, 0, False), "H4": (192.0, 157.0, 0, False),
}

P = {
    # ---- 12 V input --------------------------------------------------------------
    "J1": (181.3, 133.0, 180),       # PJ-002AH, opening at x 195; pin1 (181.3,133) pin2 (187.3,133)
    "J2": (187.8, 141.0, 270),       # PTSM push-in, wire entry at the right edge
    "F1": (180.9, 145.0, 270),       # pad1 (+12V_IN) top, pad2 (F_OUT) bottom
    "Q1": (176.0, 153.2, 0),         # tab (D = F_OUT) right, G (171, 150.9), S (171, 155.5)
    "D1": (168.3, 153.2, 90),        # 12 V zener: K (+12V) bottom, A (Q1_G) top
    "R1": (171.0, 148.5, 90),        # gate pull-down: pad1 (Q1_G) bottom
    "C1": (158.5, 156.2, 180),       # 47u bulk: + right
    "D2": (158.5, 150.2, 180),       # SMBJ15A: K (+12V) right
    "R2": (158.0, 140.0, 180),       # 12 V LED resistor: pad1 (+12V) right
    "D3": (157.5, 142.0, 90),        # 12 V LED: A top, K (GND) bottom
    # ---- 5 V buck ------------------------------------------------------------------
    "U1": (170.0, 120.0, 0),         # VIN/GND/EN left, SW/BOOT/VCC/FB right
    "C4": (165.3, 118.7, 90),        # 220n at pins 1/2
    "C2": (162.0, 117.6, 90), "C3": (158.5, 117.6, 90),   # 10u/25V input
    "R3": (165.0, 120.64, 0),        # EN top 100k: pad1 (+12V) left, pad2 (EN) right
    "R4": (165.5, 122.3, 270),       # EN bottom 15.8k: pad1 (EN) top
    "C6": (174.4, 118.7, 90),        # boot 100n: pad1 (BOOT) bottom, pad2 (SW) top
    "C5": (175.3, 120.64, 0),        # VCC 1u
    "R6": (175.1, 122.6, 0),         # FB bottom 24.3k: pad1 (FB) left
    "R5": (175.1, 123.8, 180),       # FB top 100k: pad1 (+5V_BUCK) right
    "L1": (177.5, 113.2, 0),         # pad1 (SW) left, pad2 (+5V_BUCK) right
    "C7": (185.2, 109.6, 0), "C8": (185.2, 113.1, 0),
    "C9": (185.2, 116.6, 0), "C10": (185.2, 120.1, 0),   # 22u out: pad1 (+5V) left
    "C11": (185.2, 122.8, 0),        # 100n out
    # ---- 5 V to the Red Pitaya ----------------------------------------------------
    "F2": (172.0, 105.6, 180),       # pad1 (+5V_BUCK) right, pad2 (+5V_RP) left
    "D4": (165.0, 106.3, 270),       # SMAJ5.0A: K (+5V_RP) top
    "C12": (160.5, 105.4, 270),      # 10u: pad1 top
    "R7": (156.5, 104.9, 270),       # 5 V LED resistor: pad1 top
    "D5": (156.5, 107.5, 90),        # 5 V LED: A top, K (GND) bottom
}


def main():
    b = pcbnew.LoadBoard(str(PCB))
    mm = pcbnew.FromMM
    for ref, (x, y, a, bottom) in MECH.items():
        fp = b.FindFootprintByReference(ref)
        if bottom and not fp.IsFlipped():
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        fp.SetOrientationDegrees(a)
        fp.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
        fp.SetLocked(True)
    for ref, (x, y, a) in P.items():
        fp = b.FindFootprintByReference(ref)
        if fp is None:
            raise SystemExit(f"{ref} not on the board")
        fp.SetOrientationDegrees(a)
        fp.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
    left = [fp.GetReference() for fp in b.GetFootprints()
            if fp.GetReference() not in P and fp.GetReference() not in MECH]
    # E1/E2/J7 pin check (same coordinates as the RX/TX boards)
    for ref, num, ex, ey in (("J8", "1", 146.81, 154.13), ("J8", "2", 146.81, 156.67),
                             ("J9", "1", 146.81, 103.33), ("J9", "26", 116.33, 105.87),
                             ("J7", "1", 164.0, 139.0), ("J7", "4", 164.0, 146.62)):
        p = [q for q in b.FindFootprintByReference(ref).Pads() if q.GetNumber() == num][0].GetPosition()
        if abs(pcbnew.ToMM(p.x) - ex) > 0.01 or abs(pcbnew.ToMM(p.y) - ey) > 0.01:
            raise SystemExit(f"{ref} pad {num} at ({pcbnew.ToMM(p.x)}, {pcbnew.ToMM(p.y)}), expected ({ex}, {ey})")
    b.Save(str(PCB))
    print("placed", len(P), "+", len(MECH), "mechanical; not placed:", left)


if __name__ == "__main__":
    main()
