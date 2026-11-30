"""Render a schematic (or a region of it, in mm) to PNG for review.

    python tools/sch_render.py <file.kicad_sch> <out.png> [x0 y0 x1 y1] [zoom]
"""
import subprocess
import sys
import tempfile
from pathlib import Path

import fitz

KICAD_CLI = "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"


def render(sch, out, box=None, zoom=4.0):
    with tempfile.TemporaryDirectory() as d:
        pdf = Path(d) / "s.pdf"
        subprocess.run([KICAD_CLI, "sch", "export", "pdf", str(sch), "-o", str(pdf)],
                       check=True, capture_output=True)
        doc = fitz.open(pdf)
        page = doc[0]
        k = 72 / 25.4
        clip = fitz.Rect(*(v * k for v in box)) if box else None
        page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), clip=clip).save(out)
        doc.close()


if __name__ == "__main__":
    a = sys.argv[1:]
    box = [float(v) for v in a[2:6]] if len(a) >= 6 else None
    render(a[0], a[1], box, float(a[6]) if len(a) > 6 else 4.0)
