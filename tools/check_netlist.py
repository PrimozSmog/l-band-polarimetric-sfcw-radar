"""Compare a KiCad-exported netlist with <board>/expected_nets.json.

    kicad-cli sch export netlist RX_board/RX_board.kicad_sch -o <file>.net
    python tools/check_netlist.py <file>.net [expected_nets.json]   # default: RX_board

Reports expected nets that KiCad split, KiCad nets that merge several expected
nets, and pins KiCad connected that the generator never mentioned (normally
just stacked hidden pins).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from gen_rx_schematic import parse, find, EXPECTED  # noqa: E402


def kicad_nets(path):
    tree = parse(Path(path).read_text(encoding="utf-8"))
    nets = {}
    for net in find(find(tree, "nets")[0], "net"):
        name = find(net, "name")[0][1]
        pins = {f"{find(n, 'ref')[0][1]}.{find(n, 'pin')[0][1]}" for n in find(net, "node")}
        nets[name] = pins
    return nets


def main(netfile, expected_path=EXPECTED):
    expected = json.loads(Path(expected_path).read_text(encoding="utf-8"))
    knets = kicad_nets(netfile)
    pin2k = {p: n for n, ps in knets.items() for p in ps}
    pin2e = {p: i for i, g in enumerate(expected) for p in g["pins"]}
    problems = 0
    for g in expected:
        found = {pin2k.get(p, "<unconnected>") for p in g["pins"]}
        if len(found) != 1 or "<unconnected>" in found:
            problems += 1
            print(f"SPLIT  {g['names'] or g['pins'][:2]}: {sorted(found)}")
    for name, ps in knets.items():
        groups = {pin2e[p] for p in ps if p in pin2e}
        if len(groups) > 1:
            problems += 1
            print(f"MERGE  {name}: {[expected[i]['names'] or expected[i]['pins'][:2] for i in groups]}")
    extra = sorted(p for p in pin2k if p not in pin2e and len(knets[pin2k[p]]) > 1)
    print(f"{len(expected)} expected nets, {len(knets)} KiCad nets, {problems} problem(s)")
    if extra:
        print("implicitly connected (stacked/hidden pins):", " ".join(extra))
    return problems


if __name__ == "__main__":
    sys.exit(1 if main(*sys.argv[1:3]) else 0)
