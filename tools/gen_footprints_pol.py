"""Custom footprints for the polarimetric radar (lib/LBand_Radar.pretty).

    python tools/gen_footprints_pol.py

Mini-Circuits_DQ1225  GP2S1+ (case DQ1225, 3 x 3 mm), land pattern PL-282 (datasheet page 2):
    12 pads 0.25 x 0.51 mm, pitch 0.51 mm, outer extent 3.23 mm, paddle 1.52 x 1.52 mm (pad 13).
    Pin 1 top-left, counter-clockwise (pins 1-3 left side = sum side, 7-9 opposite = outputs).
Mini-Circuits_TT2315  RDC-20-252-5WX+ (case TT2315, body 7.11 x 6.35 mm), land pattern PL-710 (page 3):
    6 pads K x H = 1.27 x 2.54 mm, pitch D = 2.54 mm, overall J = 7.87 mm.
    Top view: pins 1, 2, 3 bottom row left to right; pins 6, 5, 4 top row left to right.
"""
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "lib" / "LBand_Radar.pretty"


def font(size=1.0):
    return f"(effects (font (size {size} {size}) (thickness {0.15 * size:.3f})))"


def text(kind, val, x, y, layer, size=1.0, hide=False):
    h = " (hide yes)" if hide else ""
    return f'\t(property "{kind}" "{val}" (at {x:g} {y:g} 0) (layer "{layer}"){h} {font(size)})'


def rect(x1, y1, x2, y2, layer, w):
    return (f'\t(fp_rect (start {x1:g} {y1:g}) (end {x2:g} {y2:g}) '
            f'(stroke (width {w:g}) (type solid)) (fill no) (layer "{layer}"))')


def line(x1, y1, x2, y2, layer, w):
    return (f'\t(fp_line (start {x1:g} {y1:g}) (end {x2:g} {y2:g}) '
            f'(stroke (width {w:g}) (type solid)) (layer "{layer}"))')


def circle(x, y, r, layer, w, fill=True):
    return (f'\t(fp_circle (center {x:g} {y:g}) (end {x + r:g} {y:g}) '
            f'(stroke (width {w:g}) (type solid)) (fill {"yes" if fill else "no"}) (layer "{layer}"))')


def pad(num, x, y, w, h, paste=True):
    layers = '"F.Cu" "F.Paste" "F.Mask"' if paste else '"F.Cu" "F.Mask"'
    return f'\t(pad "{num}" smd rect (at {x:g} {y:g}) (size {w:g} {h:g}) (layers {layers}))'


def footprint(name, descr, tags, items, ref_y, val_y):
    head = [f'(footprint "{name}"', '\t(version 20260206)', '\t(generator "lband_gen_footprints")',
            '\t(generator_version "10.0")', '\t(layer "F.Cu")', f'\t(descr "{descr}")', f'\t(tags "{tags}")',
            text("Reference", "REF**", 0, ref_y, "F.SilkS"), text("Value", name, 0, val_y, "F.Fab"),
            text("Datasheet", "", 0, 0, "F.Fab", hide=True), text("Description", "", 0, 0, "F.Fab", hide=True),
            '\t(attr smd)']
    return "\n".join(head + items + ["\t(embedded_fonts no)", ")"]) + "\n"


def dq1225():
    p, L, W = 0.51, 0.51, 0.25            # pitch, pad length (outward), pad width
    c = 3.23 / 2 - L / 2                  # pad centre distance from the middle
    items = []
    for i, off in enumerate((-p, 0, p)):
        items.append(pad(1 + i, -c, off, L, W))          # left, top to bottom: 1, 2, 3
        items.append(pad(4 + i, off, c, W, L))           # bottom, left to right: 4, 5, 6
        items.append(pad(7 + i, c, -off, L, W))          # right, bottom to top: 7, 8, 9
        items.append(pad(10 + i, -off, -c, W, L))        # top, right to left: 10, 11, 12
    items.append(pad(13, 0, 0, 1.52, 1.52))
    b = 1.5
    items += [rect(-b, -b, b, b, "F.Fab", 0.1), circle(-1.05, -1.05, 0.15, "F.Fab", 0.1),
              rect(-1.95, -1.95, 1.95, 1.95, "F.CrtYd", 0.05)]
    s = 1.62                              # silk corner marks outside the pads
    for sx in (-1, 1):
        for sy in (-1, 1):
            items.append(line(sx * s, sy * s, sx * (s - 0.35), sy * s, "F.SilkS", 0.12))
            items.append(line(sx * s, sy * s, sx * s, sy * (s - 0.35), "F.SilkS", 0.12))
    items.append(circle(-2.0, -1.0, 0.12, "F.SilkS", 0.12))
    return footprint("Mini-Circuits_DQ1225",
                     "Mini-Circuits case DQ1225 (GP2S1+), 3 x 3 mm 12-pad MMIC, land pattern PL-282: pads 0.25 x 0.51 mm, pitch 0.51 mm, paddle 1.52 mm",
                     "Mini-Circuits DQ1225 GP2S1 splitter", items, -2.7, 2.7)


def tt2315():
    D, K, H, J = 2.54, 1.27, 2.54, 7.87
    yc = J / 2 - H / 2
    items = []
    for i, x in enumerate((-D, 0, D)):
        items.append(pad(1 + i, x, yc, K, H))            # bottom row: 1, 2, 3
        items.append(pad(6 - i, x, -yc, K, H))           # top row: 6, 5, 4
    bx, by = 7.11 / 2, 6.35 / 2
    items += [rect(-bx, -by, bx, by, "F.Fab", 0.1), circle(-bx + 0.8, by - 0.8, 0.25, "F.Fab", 0.1),
              rect(-bx - 0.25, -J / 2 - 0.25, bx + 0.25, J / 2 + 0.25, "F.CrtYd", 0.05)]
    s = 0.12
    for sx in (-1, 1):                     # silk: body sides between the pad rows
        items.append(line(sx * (bx + s), -by + 1.6, sx * (bx + s), by - 1.6, "F.SilkS", 0.12))
    items.append(circle(-bx - 0.6, yc, 0.15, "F.SilkS", 0.12))    # pin 1
    return footprint("Mini-Circuits_TT2315",
                     "Mini-Circuits case TT2315 (RDC-20-252-5WX+), body 7.11 x 6.35 mm, land pattern PL-710: pads 1.27 x 2.54 mm, pitch 2.54 mm, overall 7.87 mm",
                     "Mini-Circuits TT2315 RDC directional coupler", items, -J / 2 - 1.2, J / 2 + 1.2)


if __name__ == "__main__":
    for name, txt in (("Mini-Circuits_DQ1225", dq1225()), ("Mini-Circuits_TT2315", tt2315())):
        (OUT / f"{name}.kicad_mod").write_text(txt, encoding="utf-8")
        print("wrote", name)
