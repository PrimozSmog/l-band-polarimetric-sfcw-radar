"""Create the initial RX_board.kicad_pcb (outline, 4-layer stackup, Red Pitaya
mechanical markers) and the net classes / design rules in RX_board.kicad_pro.

    python tools/gen_rx_pcb_setup.py

Refuses to overwrite an existing .kicad_pcb (your routing is never touched).

Red Pitaya STEMlab 125-14 geometry (from 3D_STEM_125-14_v1.0.stp and
RPEM_Template1_Dimensions.pdf), RP model coords x right / y up, origin mid-board:
  PCB outline         x -49 .. +46, y -30 .. +30  (95 x 60 mm)
  M3 holes            (-41, +-27), (+43, +-27)
  E1/E2 pin 1/2 col.  x = -2.19 (RPEM template: 3.19 mm inside the module edge at x = +1.0,
                      42.0 mm from the M3 holes), headers run toward -x (pins 25/26 at x = -32.67)
  top header rows     pin 1 y = +26.67, pin 2 y = +24.13
  bottom header rows  pin 1 y = -24.13, pin 2 y = -26.67
  RP SMA jacks        -x edge, y = +-6.32, +-18.77
  RP heatsink         29 x 29 mm centred (-9.5, 0), top ~11.4 mm above RP PCB
KiCad coords: X = 100 + (x + 49), Y = 100 + (30 - y)  -> board (100,100)-(195,160).
"""
import json
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PCB = ROOT / "RX_board" / "RX_board.kicad_pcb"
PRO = ROOT / "RX_board" / "RX_board.kicad_pro"


def X(x):
    return round(100 + (x + 49), 3)


def Y(y):
    return round(100 + (30 - y), 3)


def U():
    return str(uuid.uuid4())


def line(x1, y1, x2, y2, layer, w=0.1):
    return (f'\t(gr_line (start {x1} {y1}) (end {x2} {y2}) (stroke (width {w}) (type solid)) '
            f'(layer "{layer}") (uuid "{U()}"))')


def rect(x1, y1, x2, y2, layer, w=0.1):
    return (f'\t(gr_rect (start {x1} {y1}) (end {x2} {y2}) (stroke (width {w}) (type solid)) '
            f'(fill no) (layer "{layer}") (uuid "{U()}"))')


def circle(x, y, r, layer, w=0.1):
    return (f'\t(gr_circle (center {x} {y}) (end {round(x + r, 3)} {y}) (stroke (width {w}) (type solid)) '
            f'(fill no) (layer "{layer}") (uuid "{U()}"))')


def text(s, x, y, layer="Dwgs.User", size=1.0):
    return (f'\t(gr_text "{s}" (at {x} {y} 0) (layer "{layer}") (uuid "{U()}") '
            f'(effects (font (size {size} {size}) (thickness 0.15)) (justify left)))')


def build_pcb():
    g = []
    # board outline = Red Pitaya PCB outline
    g.append(rect(X(-49), Y(30), X(46), Y(-30), "Edge.Cuts", 0.1))
    # mounting holes (M3) + standoff keep-out (dia 6)
    for hx in (-41, 43):
        for hy in (27, -27):
            g.append(circle(X(hx), Y(hy), 1.6, "Dwgs.User"))
            g.append(circle(X(hx), Y(hy), 3.0, "Dwgs.User", 0.05))
    # E1/E2 header footprints outlines + pin 1 crosses
    for name, y1, y2 in (("E2", 26.67, 24.13), ("E1 (Ethernet/OUT side)", -24.13, -26.67)):
        xa, xb = X(-2.19 - 12 * 2.54) - 1.27, X(-2.19) + 1.27
        ya, yb = sorted((Y(y1), Y(y2)))
        g.append(rect(round(xa, 3), round(ya - 1.27, 3), round(xb, 3), round(yb + 1.27, 3), "Dwgs.User"))
        px, py = X(-2.19), Y(y1)
        g.append(line(px - 1, py, px + 1, py, "Dwgs.User", 0.05))
        g.append(line(px, py - 1, px, py + 1, "Dwgs.User", 0.05))
        ty = round(ya - 2.2, 3) if y1 > 0 else round(yb + 2.6, 3)
        g.append(text(f"{name} pin 1 at ({px}, {py}), pin 2 at ({px}, {Y(y2)})", round(xa, 3), ty))
    # Red Pitaya heatsink (below the stack) and connector edges
    g.append(rect(X(-24.0), Y(14.5), X(5.0), Y(-14.5), "Dwgs.User", 0.05))
    g.append(text("RP heatsink below (top ~11.4 mm above RP PCB)", X(-24.0), Y(14.5) - 1.5, size=0.8))
    for sy in (18.77, 6.32, -6.32, -18.77):
        g.append(line(X(-49) - 2, Y(sy), X(-49) + 2, Y(sy), "Dwgs.User", 0.05))
    g.append(text("RP SMA edge (IN1/IN2/OUT1/OUT2 below)", X(-49) + 1, Y(-30) + 4, size=0.8))
    g.append(text("RP Ethernet / USB edge", X(46) - 22, Y(-30) + 4, size=0.8))
    g.append(text("50R GCPW: 0.38 mm track, 0.25 mm gap, GND on In1 (L2); via fence <= 2 mm pitch",
                  X(-49), Y(30) - 6, "Cmts.User", 1.0))

    layers = """	(layers
		(0 "F.Cu" signal)
		(4 "In1.Cu" power "GND")
		(6 "In2.Cu" mixed "PWR")
		(2 "B.Cu" signal)
		(9 "F.Adhes" user "F.Adhesive")
		(11 "B.Adhes" user "B.Adhesive")
		(13 "F.Paste" user)
		(15 "B.Paste" user)
		(5 "F.SilkS" user "F.Silkscreen")
		(7 "B.SilkS" user "B.Silkscreen")
		(1 "F.Mask" user)
		(3 "B.Mask" user)
		(17 "Dwgs.User" user "User.Drawings")
		(19 "Cmts.User" user "User.Comments")
		(21 "Eco1.User" user "User.Eco1")
		(23 "Eco2.User" user "User.Eco2")
		(25 "Edge.Cuts" user)
		(27 "Margin" user)
		(31 "F.CrtYd" user "F.Courtyard")
		(29 "B.CrtYd" user "B.Courtyard")
		(35 "F.Fab" user)
		(33 "B.Fab" user)
	)"""

    def cu(name, t):
        return f'\t\t\t(layer "{name}" (type "copper") (thickness {t}))'

    def diel(n, kind, t, mat, er):
        return (f'\t\t\t(layer "dielectric {n}" (type "{kind}") (thickness {t}) (material "{mat}") '
                f'(epsilon_r {er}) (loss_tangent 0.02))')

    stack = "\n".join([
        '\t\t\t(layer "F.SilkS" (type "Top Silk Screen") (color "White"))',
        '\t\t\t(layer "F.Paste" (type "Top Solder Paste"))',
        '\t\t\t(layer "F.Mask" (type "Top Solder Mask") (color "Green") (thickness 0.01))',
        cu("F.Cu", 0.035),
        diel(1, "prepreg", 0.2104, "7628", 4.4),
        cu("In1.Cu", 0.0152),
        diel(2, "core", 1.065, "FR4", 4.6),
        cu("In2.Cu", 0.0152),
        diel(3, "prepreg", 0.2104, "7628", 4.4),
        cu("B.Cu", 0.035),
        '\t\t\t(layer "B.Mask" (type "Bottom Solder Mask") (color "Green") (thickness 0.01))',
        '\t\t\t(layer "B.Paste" (type "Bottom Solder Paste"))',
        '\t\t\t(layer "B.SilkS" (type "Bottom Silk Screen") (color "White"))',
        '\t\t\t(copper_finish "ENIG")',
        '\t\t\t(dielectric_constraints no)',
    ])
    doc = f"""(kicad_pcb
	(version 20260206)
	(generator "pcbnew")
	(generator_version "10.0")
	(general
		(thickness 1.6)
		(legacy_teardrops no)
	)
	(paper "A4")
	(title_block
		(title "L-Band SFCW Radar - RX Board")
		(date "2026-11-23")
		(rev "0.4")
		(company "FERI, University of Maribor")
		(comment 1 "4-layer 1.6 mm, JLC04161H-7628: L1 sig / L2 GND / L3 PWR / L4 sig+GND")
		(comment 2 "Red Pitaya STEMlab 125-14 stack format, 95 x 60 mm")
	)
{layers}
	(setup
		(stackup
{stack}
		)
		(pad_to_mask_clearance 0)
		(allow_soldermask_bridges_in_footprints no)
		(tenting
			(front yes)
			(back yes)
		)
		(aux_axis_origin {X(-49)} {Y(-30)})
		(grid_origin {X(-49)} {Y(-30)})
	)
	(net 0 "")
{chr(10).join(g)}
	(embedded_fonts no)
)
"""
    return doc


def update_pro():
    d = json.loads(PRO.read_text(encoding="utf-8"))

    def nc(name, track, clr, via_d=0.6, via_h=0.3, prio=0):
        return {"name": name, "clearance": clr, "track_width": track, "via_diameter": via_d,
                "via_drill": via_h, "microvia_diameter": 0.3, "microvia_drill": 0.1,
                "diff_pair_width": 0.2, "diff_pair_gap": 0.25, "diff_pair_via_gap": 0.25,
                "wire_width": 6, "bus_width": 12, "line_style": 0, "priority": prio,
                "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)",
                "tuning_profile": ""}
    default = nc("Default", 0.2, 0.15)
    default["priority"] = 2147483647
    rf = ["/LNA_OUT", "/LO_J", "/LO_PAD", "/RF_P", "/RF_N", "/LO_P", "/LO_N",
          "Net-(J1-In)", "Net-(FL1-*)", "Net-(FL2-OUT)", "Net-(U1-RF_IN)",
          "Net-(T1-PRI)", "Net-(T2-PRI)", "Net-(C6-Pad1)", "Net-(C7-Pad1)",
          "Net-(C9-Pad1)", "Net-(C10-Pad1)"]
    pwr = ["GND", "/+12V_IN", "/VIN*", "/BUCK_OUT", "/BUCK_SW", "/+5V*", "/-5V*", "Net-(D1-A)"]
    d["net_settings"] = {
        "classes": [default, nc("RF_50", 0.38, 0.25, prio=0), nc("POWER", 0.5, 0.2, 0.8, 0.4, prio=1)],
        "meta": {"version": 5},
        "net_colors": None,
        "netclass_assignments": None,
        "netclass_patterns": [{"netclass": "RF_50", "pattern": p} for p in rf] +
                             [{"netclass": "POWER", "pattern": p} for p in pwr],
    }
    d.setdefault("board", {})["design_settings"] = {
        "defaults": {"board_outline_line_width": 0.1, "copper_line_width": 0.2},
        "rules": {
            "allow_blind_buried_vias": False, "allow_microvias": False, "max_error": 0.005,
            "min_clearance": 0.1, "min_connection": 0.0, "min_copper_edge_clearance": 0.3,
            "min_hole_clearance": 0.25, "min_hole_to_hole": 0.25, "min_microvia_diameter": 0.3,
            "min_microvia_drill": 0.1, "min_resolved_spokes": 2, "min_silk_clearance": 0.0,
            "min_text_height": 0.8, "min_text_thickness": 0.12, "min_through_hole_diameter": 0.3,
            "min_track_width": 0.1, "min_via_annular_width": 0.1, "min_via_diameter": 0.5,
            "solder_mask_to_copper_clearance": 0.0, "use_height_for_length_calcs": True},
        "track_widths": [0.0, 0.2, 0.38, 0.5, 1.0],
        "via_dimensions": [{"diameter": 0.0, "drill": 0.0}, {"diameter": 0.6, "drill": 0.3},
                           {"diameter": 0.8, "drill": 0.4}],
        "diff_pair_dimensions": [],
    }
    d["boards"] = d.get("boards") or []
    PRO.write_text(json.dumps(d, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    if PCB.exists() and "--force" not in sys.argv:
        sys.exit(f"{PCB} exists - not overwriting (use --force only on an unrouted board)")
    PCB.write_text(build_pcb(), encoding="utf-8")
    update_pro()
    print(f"wrote {PCB}\nupdated {PRO}")
