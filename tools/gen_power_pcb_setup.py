"""Create the initial POWER_board.kicad_pcb (outline, 4-layer stackup, Red Pitaya
mechanical markers, heatsink window) and the net classes / rules in POWER_board.kicad_pro.

    python tools/gen_power_pcb_setup.py

Same geometry, stackup and rules as the RX/TX boards (gen_rx_pcb_setup.py), plus a
diamond window over the Red Pitaya heatsink (rotated 45 deg) so its heat rises
freely. Refuses to overwrite an existing board.
Afterwards: rx_round_outline.py (R = 3 mm outer corners), then import_netlist.py.
"""
import json
import sys
from pathlib import Path

import gen_rx_pcb_setup as base

ROOT = Path(__file__).resolve().parent.parent
PCB = ROOT / "POWER_board" / "POWER_board.kicad_pcb"
PRO = ROOT / "POWER_board" / "POWER_board.kicad_pro"

PWR = ["GND", "/+12V_IN", "/F_OUT", "/+12V", "/+5V_BUCK", "/+5V_RP", "/BUCK_SW"]
# Heatsink window. The RP heatsink (29 x 29 mm, fins ~11.5 mm high, centred at KiCad (139.5, 130))
# is rotated 45 deg on the Red Pitaya (checked in its STEP model, 2026-11-26), so the window is a
# diamond = heatsink + 1 mm, with the bottom tip cut flat to keep 1 mm from the E1 pads (y 151.59).
HX, HY = 139.5, 130.0
HD = 29.0 / 2 ** 0.5 + 1.0 * 2 ** 0.5          # half diagonal incl. 1 mm margin (21.92)
YCUT = 149.7                                    # flat bottom
WIN_PTS = [(HX, HY - HD), (HX + HD, HY), (HX + HD - (YCUT - HY), YCUT),
           (HX - HD + (YCUT - HY), YCUT), (HX - HD, HY)]
WR = 1.0                                        # corner radius (router bit)


def window():
    """Closed Edge.Cuts polygon WIN_PTS with every corner filleted to radius WR."""
    import math
    U = base.U
    n = len(WIN_PTS)
    fil = []                                    # (tangent point in, arc mid, tangent point out)
    for i in range(n):
        p0, p1, p2 = WIN_PTS[i - 1], WIN_PTS[i], WIN_PTS[(i + 1) % n]
        a = (p0[0] - p1[0], p0[1] - p1[1]); c = (p2[0] - p1[0], p2[1] - p1[1])
        la, lc = math.hypot(*a), math.hypot(*c)
        a = (a[0] / la, a[1] / la); c = (c[0] / lc, c[1] / lc)
        ang = math.acos(max(-1.0, min(1.0, a[0] * c[0] + a[1] * c[1])))
        t = WR / math.tan(ang / 2)              # distance corner -> tangent points
        ti = (p1[0] + a[0] * t, p1[1] + a[1] * t); to = (p1[0] + c[0] * t, p1[1] + c[1] * t)
        bis = (a[0] + c[0], a[1] + c[1]); lb = math.hypot(*bis); bis = (bis[0] / lb, bis[1] / lb)
        d = WR / math.sin(ang / 2) - WR         # corner -> arc midpoint
        mid = (p1[0] + bis[0] * d, p1[1] + bis[1] * d)
        fil.append((ti, mid, to))
    r = lambda v: round(v, 4)
    out = []
    for i in range(n):
        ti, mid, to = fil[i]
        nxt = fil[(i + 1) % n][0]
        out.append(f'\t(gr_arc (start {r(ti[0])} {r(ti[1])}) (mid {r(mid[0])} {r(mid[1])}) (end {r(to[0])} {r(to[1])}) '
                   f'(stroke (width 0.1) (type solid)) (layer "Edge.Cuts") (uuid "{U()}"))')
        out.append(base.line(r(to[0]), r(to[1]), r(nxt[0]), r(nxt[1]), "Edge.Cuts", 0.1))
    return "\n".join(out)


def build_pcb():
    doc = base.build_pcb()
    doc = doc.replace('(title "L-Band SFCW Radar - RX Board")', '(title "L-Band SFCW Radar - Power Board")')
    doc = doc.replace('(date "2026-11-23")', '(date "2026-11-26")').replace('(rev "0.4")', '(rev "0.1")')
    doc = doc.replace('L1 sig / L2 GND / L3 PWR / L4 sig+GND', 'L1 parts+power / L2 GND / L3 GND / L4 GND')
    return doc.replace("\t(embedded_fonts no)\n)", window() + "\n\t(embedded_fonts no)\n)")


def update_pro():
    base.PRO = PRO
    base.update_pro()
    d = json.loads(PRO.read_text(encoding="utf-8"))
    for c in d["net_settings"]["classes"]:
        if c["name"] == "POWER":
            c["track_width"] = 1.0
    d["net_settings"]["netclass_patterns"] = [{"netclass": "POWER", "pattern": p} for p in PWR]
    PRO.write_text(json.dumps(d, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    if PCB.exists() and "--force" not in sys.argv:
        sys.exit(f"{PCB} exists - not overwriting (use --force only on an unrouted board)")
    PCB.write_text(build_pcb(), encoding="utf-8")
    update_pro()
    print(f"wrote {PCB}\nupdated {PRO}")
