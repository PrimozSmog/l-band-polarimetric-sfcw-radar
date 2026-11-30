"""Make simple STEP bodies for the Samtec ESQ stack sockets (lib/LBand_Radar.3dshapes/).

    python tools/make_esq_models.py

Samtec's own models need a login, and KiCad's STEP export ignores model scaling, so each body is a
KiCad "board" with the socket's outline and its body height (ESQ chart "B") as board thickness,
exported board-only (thickness + 0.07 mm: the export subtracts the copper). Coordinates are those of KiCad's PinSocket footprints (pin 1 at the origin,
second column at x -2.54, rows at +2.54 mm), so the STEP drops straight onto J7/J8/J9 as an extra
model next to the generic one (which shows the pins). Body: (2.54 x N + 0.51) x 4.95 mm (dual) or
x 2.41 mm (single), centred on the pins.
"""
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "lib" / "LBand_Radar.3dshapes"
CLI = r"C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"
O = 100.0                                   # draw at +100 mm, export with that as origin

MODELS = {  # name: (rows, positions per row, body height B)
    "Samtec_ESQ-113-xx-G-D_B11.05": (2, 13, 11.05),
    "Samtec_ESQ-113-34-G-D_B16.13": (2, 13, 16.13),
    "Samtec_ESQ-104-xx-G-S_B11.05": (1, 4, 11.05),
}


def body_rect(rows, n):
    length = 2.54 * n + 0.51
    width = 4.95 if rows == 2 else 2.41
    cx = -1.27 if rows == 2 else 0.0
    cy = 2.54 * (n - 1) / 2
    return cx - width / 2, cy - length / 2, cx + width / 2, cy + length / 2


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for name, (rows, n, h) in MODELS.items():
            x0, y0, x1, y1 = body_rect(rows, n)
            pcb = Path(tmp) / f"{name}.kicad_pcb"
            pcb.write_text(f"""(kicad_pcb (version 20260206) (generator "pcbnew") (generator_version "10.0")
	(general (thickness {h + 0.07:.2f}) (legacy_teardrops no))
	(paper "A4")
	(layers (0 "F.Cu" signal) (2 "B.Cu" signal) (25 "Edge.Cuts" user))
	(setup (pad_to_mask_clearance 0))
	(net 0 "")
	(gr_rect (start {O + x0:.3f} {O + y0:.3f}) (end {O + x1:.3f} {O + y1:.3f}) (stroke (width 0.05) (type solid)) (fill no) (layer "Edge.Cuts"))
)
""", encoding="utf-8")
            out = OUT / f"{name}.step"
            subprocess.run([CLI, "pcb", "export", "step", "--force", "--board-only", "--user-origin", f"{O}x{O}mm",
                            "-o", str(out), str(pcb)], check=True, capture_output=True)
            print(f"{out.name}: {x1 - x0:.2f} x {y1 - y0:.2f} x {h} mm")


if __name__ == "__main__":
    main()
