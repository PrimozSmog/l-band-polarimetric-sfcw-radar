#!/bin/sh
# Rebuild the power board from scratch: schematic -> ERC/netlist check -> new PCB (outline,
# window, rules) -> netlist import -> placement.  ONLY for the unrouted board: it deletes
# POWER_board.kicad_pcb.  Usage: sh tools/rebuild_power_pcb.sh <scratch dir>
set -e
cd "$(dirname "$0")/.."
S="$1"
K="/c/Program Files/KiCad/10.0/bin/kicad-cli.exe"
KP="/c/Program Files/KiCad/10.0/bin/python.exe"
F='swig|image handler'
(cd tools && "$KP" gen_power_schematic.py >/dev/null)
"$K" sch erc --severity-all --format json -o "$S/pwr_erc.json" POWER_board/POWER_board.kicad_sch >/dev/null
"$KP" -c "import json,sys; d=json.load(open(sys.argv[1])); print('ERC', sum(len(s['violations']) for s in d['sheets']))" "$S/pwr_erc.json"
"$K" sch export netlist --format kicadsexpr -o "$S/pwr.net" POWER_board/POWER_board.kicad_sch >/dev/null
"$KP" tools/check_netlist.py "$S/pwr.net" POWER_board/expected_nets.json | sed -n 1p
"$K" sch export pdf -o POWER_board/POWER_board_schematic.pdf POWER_board/POWER_board.kicad_sch >/dev/null
rm -f POWER_board/POWER_board.kicad_pcb
(cd tools && "$KP" gen_power_pcb_setup.py >/dev/null \
  && "$KP" rx_round_outline.py ../POWER_board/POWER_board.kicad_pcb ../POWER_board/POWER_board.kicad_pcb 2>&1 | grep -v -E "$F" \
  && "$KP" import_netlist.py ../POWER_board/POWER_board.kicad_pcb "$S/pwr.net" 2>&1 | grep -v -E "$F" \
  && "$KP" place_power_all.py 2>&1 | grep -v -E "$F")
