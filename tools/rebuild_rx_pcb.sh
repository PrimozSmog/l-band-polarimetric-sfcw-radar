#!/bin/sh
# Full scripted rebuild of the dual-RX board from the schematic (PCB editor closed). ~15 min.
# Placement -> routing -> zones -> finishing -> DRC with schematic parity. See DETAILED_DESIGN.md section 8.
set -e
cd "$(dirname "$0")/.."
KP="C:/Program Files/KiCad/10.0/bin/python.exe"
CLI="C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"
B=RX_board/RX_board.kicad_pcb
T=${TMPDIR:-/tmp}/rxp_build
mkdir -p "$T"
sh tools/build_rx_board.sh
"$KP" tools/route/export_geom_tx.py $B "$T/geom.json"
python tools/route/route_rxp.py "$T/geom.json" "$T/routes.json" > "$T/route.log"
grep -v "^routed" "$T/route.log"
"$KP" tools/route/apply_routes_rxp.py "$T/routes.json" $B
python -c "import json,sys; open(sys.argv[2],'w').write(chr(10).join(json.load(open(sys.argv[1]))['rf_nets']))" "$T/routes.json" "$T/rf_nets.txt"
"$KP" tools/route/rf_fillet.py $B "$T/rf_nets.txt"          # RF corners -> tangent arcs
"$CLI" pcb drc --format json --severity-all --refill-zones -o "$T/drc0.json" $B > /dev/null
"$KP" tools/rxp_finalize.py $B "$T/drc0.json"
"$KP" tools/rx_stitch_vias.py $B $B
"$CLI" pcb drc --format json --severity-all --refill-zones -o "$T/drc1.json" $B > /dev/null
"$KP" tools/place_rx_silk.py $B $B "$T/drc1.json"
"$CLI" pcb drc --format json --severity-all --refill-zones -o "$T/drc2.json" $B > /dev/null
"$KP" tools/place_rx_silk.py $B $B "$T/drc2.json"      # second pass: the labels moved some refs
"$CLI" pcb drc --format json --severity-all --refill-zones --schematic-parity -o "$T/drc.json" $B > /dev/null
python -c "
import json, collections
d = json.load(open('$T/drc.json'))
print(dict(collections.Counter((v['type'], v['severity']) for v in d['violations'])),
      'unconnected', len(d['unconnected_items']), 'parity', len(d.get('schematic_parity', [])))"
