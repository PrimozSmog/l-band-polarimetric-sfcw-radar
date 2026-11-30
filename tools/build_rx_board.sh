#!/bin/sh
# Rebuild the dual-RX board from the schematic (PCB editor closed). Overwrites RX_board.kicad_pcb.
set -e
cd "$(dirname "$0")/.."
KP="C:/Program Files/KiCad/10.0/bin/python.exe"
CLI="C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"
B=RX_board/RX_board.kicad_pcb
python tools/gen_rxp_pcb_setup.py --force
"$CLI" sch export netlist --format kicadsexpr -o RX_board/RX_board.net RX_board/RX_board.kicad_sch
"$KP" tools/import_netlist.py $B RX_board/RX_board.net
"$KP" tools/rx_round_outline.py $B $B
"$KP" tools/stack_sockets.py $B $B RX
"$KP" tools/place_rxp.py $B
