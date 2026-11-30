"""Build STACK_assembly/: a KiCad project that shows the whole stack in the 3D viewer.

    python tools/gen_stack_assembly.py            # export board STEPs + write the project
    python tools/gen_stack_assembly.py --no-export  # only rewrite the .kicad_pcb (heights changed)

The "board" of this project is the Red Pitaya PCB outline (95 x 60 mm, 1.6 mm); the Red
Pitaya STEP (datasheets/RedPitaya_3Dmodel.stp, git-ignored) sits on it, and each of our
boards is a footprint whose 3D model is that board's exported STEP, lifted by its stack
height. Open STACK_assembly.kicad_pcb and press Alt+3.

Heights follow the Samtec ESQ sockets chosen 2026-11-26 (body seated on the RP header
plastic / on the board below): power board underside 18.63 mm above the RP PCB, then
8.51 mm Samtec SSQ bodies between our boards (TX tails trimmed to ~5 mm).
"""
import subprocess
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "STACK_assembly"
CLI = r"C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"
RP_STEP = ROOT / "datasheets" / "RedPitaya_3Dmodel.stp"
T = 1.6                        # board thickness
CX, CY = 147.5, 130.0          # board centre (KiCad), = STEP export origin of our boards
RP_ORIGIN = (149.0, 130.0)     # Red Pitaya model origin (model x -1.5 = board centre)
RP_Z = 0.0                     # RP model z offset (model z 0 = RP PCB top)

GAP_RP_PWR = 18.63             # RP PCB top -> power board underside (ESQ-113-34: 2.5 RP header plastic + 16.13 body)
GAP_STACK = 8.51               # board top -> next board underside (Samtec SSQ body 8.51 mm)
Z_PWR = GAP_RP_PWR
Z_TX = Z_PWR + T + GAP_STACK
Z_RX = Z_TX + T + GAP_STACK
BOARDS = [("PWR", "POWER_board", Z_PWR), ("TX", "TX_board", Z_TX), ("RX", "RX_board", Z_RX)]


def U():
    return str(uuid.uuid4())


def export_steps():
    (OUT / "models").mkdir(parents=True, exist_ok=True)
    for _, name, _ in BOARDS:
        out = OUT / "models" / f"{name}.step"
        subprocess.run([CLI, "pcb", "export", "step", "--force", "--subst-models",
                        "--user-origin", f"{CX}x{CY}mm", "-o", str(out),
                        str(ROOT / name / f"{name}.kicad_pcb")], check=True)
        print("exported", out.name)


def footprint(ref, x, y, model, z):
    # model z offset is from the carrier's top surface; our board STEPs have z 0 at their underside
    return f"""	(footprint "Stack:{ref}" (layer "F.Cu") (uuid "{U()}") (at {x} {y})
		(property "Reference" "{ref}" (at 0 0 0) (layer "F.SilkS") (hide yes) (uuid "{U()}")
			(effects (font (size 1 1) (thickness 0.15))))
		(property "Value" "{ref}" (at 0 0 0) (layer "F.Fab") (hide yes) (uuid "{U()}")
			(effects (font (size 1 1) (thickness 0.15))))
		(attr board_only exclude_from_pos_files exclude_from_bom)
		(model "{model}" (offset (xyz 0 0 {z})) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))
	)"""


def write_pcb():
    fps = [footprint("RP", *RP_ORIGIN, RP_STEP.as_posix(), RP_Z)]
    for ref, name, z in BOARDS:
        fps.append(footprint(ref, CX, CY, f"${{KIPRJMOD}}/models/{name}.step", round(z, 3)))
    outline = (f'\t(gr_rect (start 100 100) (end 195 160) (stroke (width 0.1) (type solid)) '
               f'(fill no) (layer "Edge.Cuts") (uuid "{U()}"))')
    note = (f'\t(gr_text "Stack heights (mm above RP PCB top): power {Z_PWR}, TX {Z_TX:.2f}, RX {Z_RX:.2f} '
            f'- Samtec ESQ stack" (at 100 97 0) (layer "Cmts.User") (uuid "{U()}") '
            f'(effects (font (size 1 1) (thickness 0.15)) (justify left)))')
    pcb = f"""(kicad_pcb
	(version 20260206)
	(generator "pcbnew")
	(generator_version "10.0")
	(general (thickness {T}) (legacy_teardrops no))
	(paper "A4")
	(title_block (title "L-Band SFCW Radar - stack assembly (3D view only)") (date "2026-11-26"))
	(layers
		(0 "F.Cu" signal)
		(2 "B.Cu" signal)
		(5 "F.SilkS" user "F.Silkscreen")
		(7 "B.SilkS" user "B.Silkscreen")
		(1 "F.Mask" user)
		(3 "B.Mask" user)
		(19 "Cmts.User" user "User.Comments")
		(25 "Edge.Cuts" user)
		(31 "F.CrtYd" user "F.Courtyard")
		(29 "B.CrtYd" user "B.Courtyard")
		(35 "F.Fab" user)
		(33 "B.Fab" user)
	)
	(setup (pad_to_mask_clearance 0))
	(net 0 "")
{chr(10).join(fps)}
{outline}
{note}
	(embedded_fonts no)
)
"""
    OUT.mkdir(exist_ok=True)
    (OUT / "STACK_assembly.kicad_pcb").write_text(pcb, encoding="utf-8")
    pro = OUT / "STACK_assembly.kicad_pro"
    if not pro.exists():
        pro.write_text('{\n  "meta": {"filename": "STACK_assembly.kicad_pro", "version": 3}\n}\n', encoding="utf-8")
    print(f"wrote {OUT / 'STACK_assembly.kicad_pcb'}  (power {Z_PWR}, TX {Z_TX:.2f}, RX {Z_RX:.2f})")


if __name__ == "__main__":
    if not RP_STEP.exists():
        sys.exit(f"{RP_STEP} missing: unzip datasheets/3D_STEM_125-14_v1.0.zip there first")
    if "--no-export" not in sys.argv:
        export_steps()
    write_pcb()
