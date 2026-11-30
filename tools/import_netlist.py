"""Load a KiCad netlist into a board: the scripted equivalent of
"Update PCB from Schematic" for a NEW board (kicad-cli cannot do this).

    kicad-cli sch export netlist --format kicadsexpr -o board.net board.kicad_sch
    "C:/Program Files/KiCad/10.0/bin/python.exe" tools/import_netlist.py board.kicad_pcb board.net

Adds every component's footprint (library from the project's fp-lib-table: KiCad's
standard libraries or ../lib/LBand_Radar.pretty), sets reference, value, fields,
DNP / exclude flags and the symbol link (path), creates the nets and assigns pads
by pin number. Footprints land in a grid beside the board; placement comes after.
Refuses to run on a board that already has footprints.
"""
import sys
from pathlib import Path

import pcbnew

sys.path.insert(0, str(Path(__file__).parent))
from gen_rx_schematic import parse, find  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LIBDIRS = {"LBand_Radar": ROOT / "lib" / "LBand_Radar.pretty"}
STD = Path(r"C:/Program Files/KiCad/10.0/share/kicad/footprints")


def libdir(lib):
    return LIBDIRS.get(lib, STD / f"{lib}.pretty")


def val(node, key):
    f = find(node, key)
    return f[0][1] if f and len(f[0]) > 1 else ""


def main(pcb_path, net_path):
    b = pcbnew.LoadBoard(pcb_path)
    if len(b.GetFootprints()):
        sys.exit("board already has footprints - not importing")
    tree = parse(Path(net_path).read_text(encoding="utf-8"))
    comps = find(find(tree, "components")[0], "comp")
    nets = find(find(tree, "nets")[0], "net")

    netinfo = {}
    for n in nets:
        name = val(n, "name")
        ni = pcbnew.NETINFO_ITEM(b, name)
        b.Add(ni)
        netinfo[name] = ni
    pin_net = {}
    for n in nets:
        name = val(n, "name")
        for node in find(n, "node"):
            pin_net[(val(node, "ref"), val(node, "pin"))] = name

    mm = pcbnew.FromMM
    for i, c in enumerate(comps):
        ref, value, fpid = val(c, "ref"), val(c, "value"), val(c, "footprint")
        lib, name = fpid.split(":", 1)
        fp = pcbnew.FootprintLoad(str(libdir(lib)), name)
        if fp is None:
            sys.exit(f"{ref}: footprint {fpid} not found")
        fp.SetFPIDAsString(fpid)
        fp.SetReference(ref)
        fp.SetValue(value)
        fields = {val(f, "name"): (f[2] if len(f) > 2 else "") for f in find(find(c, "fields")[0], "field")} \
            if find(c, "fields") else {}
        have = {f.GetName(): f for f in fp.GetFields()}
        for k, v in fields.items():
            if k in ("Reference", "Value", "Footprint"):
                continue
            if k in have:
                have[k].SetText(str(v))
            else:
                fld = pcbnew.PCB_FIELD(fp, fp.GetNextFieldOrdinal(), k)
                fld.SetText(str(v))
                fld.SetVisible(False)
                fld.SetLayer(pcbnew.F_Fab)
                fp.Add(fld)
        props = {val(p, "name"): val(p, "value") for p in find(c, "property")}
        if "dnp" in props:
            fp.SetDNP(True)
        fp.SetExcludedFromBOM("exclude_from_bom" in props)      # symbol decides, not the library
        sheet = val(find(c, "sheetpath")[0], "tstamps")
        fp.SetPath(pcbnew.KIID_PATH(sheet + val(c, "tstamps")))
        fp.SetPosition(pcbnew.VECTOR2I(mm(205 + (i % 10) * 9), mm(100 + (i // 10) * 9)))
        b.Add(fp)
        for p in fp.Pads():
            nn = pin_net.get((ref, p.GetNumber()))
            if nn:
                p.SetNet(netinfo[nn])
    b.BuildConnectivity()
    b.Save(pcb_path)
    print(f"imported {len(comps)} footprints, {len(nets)} nets into {pcb_path}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
