"""Create the empty dual-RX board RX_board/RX_board.kicad_pcb (outline, 4-layer stackup, Red Pitaya
markers; same as the base RX board) and the net classes / rules in RX_board.kicad_pro.

    python tools/gen_rxp_pcb_setup.py            # refuses to overwrite an existing board

Then (KiCad python, see tools/build_rx_board.sh):
    import_netlist.py -> rx_round_outline.py -> stack_sockets.py RX -> place_rxp.py
Layers: F.Cu signal, In1 GND, In2 GND (power is routed on tracks: three 5 V rails), B.Cu signal + GND.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import gen_rx_pcb_setup as base  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PCB = ROOT / "RX_board" / "RX_board.kicad_pcb"
PRO = ROOT / "RX_board" / "RX_board.kicad_pro"

# 50 ohm nets (schematic auto names); the router sets the widths, the class sets DRC clearance
RF = ["Net-(J4-In)", "Net-(C36-Pad1)", "Net-(C37-Pad2)", "Net-(U9-RF_OUT)",
      "Net-(C38-Pad2)", "Net-(C39-Pad1)", "Net-(U10-RF_IN)", "Net-(U10-RF_OUT*", "Net-(C40-Pad2)",
      "Net-(C41-Pad2)", "Net-(PS1-*)", "Net-(T1-PRI)", "Net-(T2-PRI)", "Net-(C44-Pad1)", "Net-(C45-Pad1)",
      "Net-(C47-Pad1)", "Net-(C48-Pad1)",
      "/CAL_H", "/CAL_V", "Net-(J6-In)", "Net-(J11-In)", "Net-(FL*", "Net-(U12-*", "Net-(U15-*",
      "Net-(C52-Pad2)", "Net-(C53-Pad2)", "Net-(C73-Pad2)", "Net-(C74-Pad2)", "Net-(T3-PRI)", "Net-(T4-PRI)",
      "Net-(C55-Pad1)", "Net-(C56-Pad1)", "Net-(C76-Pad1)", "Net-(C77-Pad1)"]
# not in RF_50: the short links at the 0.5 mm pitch QFN pins (TRF LO in, ADL5380 RF / LO in), Default 0.15 mm
PWR = ["GND", "/+12V_IN", "/VIN*", "/BUCK_OUT", "Net-(U1-SW)", "/+5V*", "/-4V5", "Net-(D1-A)",
       "Net-(U5-OUT)"]


def build_pcb():
    doc = base.build_pcb()
    doc = doc.replace('(title "L-Band SFCW Radar - RX Board")',
                      '(title "L-Band Polarimetric SFCW Radar - Dual RX Board")')
    doc = doc.replace('(date "2026-11-23")', '(date "2026-11-30")').replace('(rev "0.4")', '(rev "0.1")')
    doc = doc.replace('(6 "In2.Cu" mixed "PWR")', '(6 "In2.Cu" power "GND2")')
    doc = doc.replace("L1 sig / L2 GND / L3 PWR / L4 sig+GND", "L1 sig / L2 GND / L3 GND / L4 sig+GND")
    return doc


def update_pro():
    base.PRO = PRO
    base.update_pro()
    d = json.loads(PRO.read_text(encoding="utf-8"))
    ns = d["net_settings"]
    ns["netclass_patterns"] = ([{"netclass": "RF_50", "pattern": p} for p in RF] +
                               [{"netclass": "POWER", "pattern": p} for p in PWR])
    ns["classes"][2]["clearance"] = 0.15      # POWER: 0.65 mm pitch VSSOP pins next to 5 V
    d["board"]["design_settings"]["rules"]["min_via_diameter"] = 0.45
    d["board"]["design_settings"]["rules"]["min_through_hole_diameter"] = 0.2
    PRO.write_text(json.dumps(d, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    if PCB.exists() and "--force" not in sys.argv:
        sys.exit(f"{PCB} exists - not overwriting (use --force only on an unrouted board)")
    PCB.write_text(build_pcb(), encoding="utf-8")
    update_pro()
    print(f"wrote {PCB}\nupdated {PRO}")
