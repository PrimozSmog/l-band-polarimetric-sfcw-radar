"""Change one part's Value (and optionally Description / MPN) in a schematic and its PCB in place,
without regenerating anything (keeps the schematic <-> PCB link).

    python tools/set_part_value.py <board_dir/board> <REF> <value> ["description"] ["mpn"]
    e.g. python tools/set_part_value.py TX_board/TX_board C29 10u "VrefVCO2 ..." "GRM155R60J106ME15D"
"""
import re
import sys


def block(t, ref, head):
    i = t.find(f'"Reference" "{ref}"')
    if i < 0:
        raise SystemExit(f"{ref} not found")
    start = t.rfind(head, 0, i)
    d, k = 0, start
    while True:
        c = t[k]
        if c == "(":
            d += 1
        elif c == ")":
            d -= 1
            if d == 0:
                return start, k + 1
        elif c == '"':
            k += 1
            while t[k] != '"':
                k += 2 if t[k] == "\\" else 1
        k += 1


def setprop(blk, name, val):
    new, n = re.subn(rf'(\(property "{name}" )"[^"]*"', lambda m: m.group(1) + f'"{val}"', blk, count=1)
    return new, n


def main(base, ref, value, desc=None, mpn=None):
    for path, head in ((base + ".kicad_sch", "(symbol"), (base + ".kicad_pcb", "(footprint")):
        t = open(path, encoding="utf-8").read()
        s, e = block(t, ref, head)
        blk = t[s:e]
        blk, n = setprop(blk, "Value", value)
        assert n == 1, (path, "Value")
        if desc is not None:
            blk, n = setprop(blk, "Description", desc)
        if mpn is not None:
            blk2, n = setprop(blk, "MPN", mpn)
            if n:
                blk = blk2
            else:
                print(f"  {path}: no MPN field on {ref} (left as is)")
        t = t[:s] + blk + t[e:]
        open(path, "w", encoding="utf-8").write(t)
        print(f"{path}: {ref} = {value}")


if __name__ == "__main__":
    main(*sys.argv[1:])
