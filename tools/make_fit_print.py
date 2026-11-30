"""1:1 fit-check print of the stack boards against the Red Pitaya (docs/fit_check_1to1.pdf).

    "C:/Program Files/KiCad/10.0/bin/python.exe" tools/make_fit_print.py

One page per board (power, TX, RX): outline, pad openings (F.Mask) with the drill holes shown
at real size, labels for E1/E2 pin 1 and J7, and a 50 mm scale bar to check the print.
Print at 100 % / "actual size", lay it on the Red Pitaya and push the E1/E2 pins through.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

import pcbnew

ROOT = Path(__file__).resolve().parent.parent
CLI = r"C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"
OUT = ROOT / "docs" / "fit_check_1to1.pdf"
MM = pcbnew.FromMM


def P(x, y):
    return pcbnew.VECTOR2I(MM(x), MM(y))


def annotate(src, dst, title):
    b = pcbnew.LoadBoard(str(src))
    L = pcbnew.Eco1_User

    def line(a, c, w=0.25):
        s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(P(*a)); s.SetEnd(P(*c)); s.SetLayer(L); s.SetWidth(MM(w)); b.Add(s)

    def text(t, x, y, h=1.6, left=True):
        o = pcbnew.PCB_TEXT(b)
        o.SetText(t); o.SetLayer(L); o.SetPosition(P(x, y))
        o.SetTextSize(pcbnew.VECTOR2I(MM(h), MM(h))); o.SetTextThickness(MM(h * 0.15))
        if left:
            o.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT)
        b.Add(o)

    # scale bar 50 mm below the board with 10 mm ticks
    line((100, 168), (150, 168), 0.3)
    for i in range(6):
        line((100 + 10 * i, 166.5), (100 + 10 * i, 169.5), 0.2)
    text("0", 99.4, 171.5, 1.4); text("50 mm  - measure this: print must be at 100 % / actual size", 149.4, 171.5, 1.4)
    text(f"{title} - 1:1 fit check against the Red Pitaya (top view)", 100, 94, 2.0)
    text("E2 pin 1", 148.4, 101.0, 1.3)
    text("E1 pin 1", 148.4, 156.0, 1.3)
    text("J7", 165.6, 143.5, 1.3)
    text("SMA side", 101, 131, 1.3)
    text("Ethernet / USB side", 172, 131, 1.3)
    b.Save(str(dst))


def main():
    """KiCad python writes one PDF per board; the system python merges them (KiCad has no PyMuPDF)."""
    tmp = Path(tempfile.gettempdir()) / "fit_check_pages"
    tmp.mkdir(exist_ok=True)
    for name, title in (("POWER", "Power board"), ("TX", "TX board"), ("RX", "RX board")):
        src = ROOT / f"{name}_board" / f"{name}_board.kicad_pcb"
        tmp_pcb = tmp / f"{name}_fit.kicad_pcb"
        annotate(src, tmp_pcb, title)
        subprocess.run([CLI, "pcb", "export", "pdf", "-o", str(tmp / f"{name}.pdf"), "-l", "Edge.Cuts,F.Mask,Eco1.User",
                        "--mode-single", "--black-and-white", "--drill-shape-opt", "2", "--scale", "1",
                        str(tmp_pcb)], check=True, capture_output=True)
    merge = ("import fitz,sys; o=fitz.open(); "
             "[o.insert_pdf(fitz.open(sys.argv[1]+'/'+n+'.pdf')) for n in ('POWER','TX','RX')]; o.save(sys.argv[2])")
    print("pages in", tmp, "- merge them with the system python (PyMuPDF) into", OUT)


if __name__ == "__main__":
    sys.exit(main())
