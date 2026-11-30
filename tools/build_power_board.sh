#!/bin/sh
# Full power board build: rebuild_power_pcb.sh (schematic -> new PCB -> placement), hand routes,
# GND pours, stitching vias, designators, labels, DRC.  Deletes the existing power PCB!
# Usage: sh tools/build_power_board.sh <scratch dir>
set -e
cd "$(dirname "$0")/.."
S="$1"
KP="/c/Program Files/KiCad/10.0/bin/python.exe"
K="/c/Program Files/KiCad/10.0/bin/kicad-cli.exe"
F='swig|image handler'
B=POWER_board/POWER_board.kicad_pcb
sh tools/rebuild_power_pcb.sh "$S"
python tools/route/route_power.py "$S/pwr_routes.json"
"$KP" tools/route/apply_routes.py "$S/pwr_routes.json" $B GND 2>&1 | grep -v -E "$F" | tail -1
"$KP" tools/rx_stitch_vias.py $B $B 2>&1 | grep -v -E "$F"
"$K" pcb drc --format json -o "$S/pwr_silk.json" $B >/dev/null || true
"$KP" tools/place_rx_silk.py $B $B "$S/pwr_silk.json" 2>&1 | grep -v -E "$F" | head -1
"$KP" tools/stack_sockets.py $B $B POWER 2>&1 | grep -v -E "$F"
(cd tools && "$KP" power_labels.py ../$B ../$B 2>&1 | grep -v -E "$F")
"$K" pcb drc --format json --schematic-parity -o "$S/pwr_final.json" $B | grep Found || true
"$KP" -c "
import json,collections,sys; d=json.load(open(sys.argv[1]))
print(collections.Counter(v['type'] for v in d['violations']))
for v in d['violations']: print(' ', v['type'], [i['description'][:50] for i in v['items']], v['items'][0].get('pos'))
for u in d['unconnected_items']: print('  UNCONN', [i['description'][:55] for i in u['items']])" "$S/pwr_final.json"
