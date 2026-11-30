#!/bin/sh
# Fab outputs for one board into <BOARD>_board/fab/: Gerbers + drill (zipped for JLC), CPL, assembly PDFs,
# KiCad BOM.  The Farnell BOM is hand-maintained next to them.  Usage: sh tools/export_fab.sh RX|TX|POWER
set -e
cd "$(dirname "$0")/../$1_board"
K="/c/Program Files/KiCad/10.0/bin/kicad-cli.exe"
P=$1_board.kicad_pcb
D=fab
rm -rf $D/gerbers; mkdir -p $D/gerbers
"$K" pcb export gerbers -o $D/gerbers/ -l F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts --subtract-soldermask --check-zones $P >/dev/null
"$K" pcb export drill -o $D/gerbers/ --format excellon --excellon-separate-th --generate-map --map-format gerberx2 $P >/dev/null
"$K" pcb export pos -o $D/$1_board-pos.csv --format csv --units mm --side both --exclude-dnp $P >/dev/null
"$K" pcb export pdf -o $D/$1_board-assembly-top.pdf -l F.Fab,F.Silkscreen,Edge.Cuts --mode-single --cdnp --black-and-white $P >/dev/null
"$K" pcb export pdf -o $D/$1_board-assembly-bottom.pdf -l B.Fab,B.Silkscreen,Edge.Cuts --mode-single --cdnp --black-and-white --mirror $P >/dev/null
"$K" sch export bom --fields 'Reference,Value,Footprint,MPN,Description,${QUANTITY},${DNP}' --labels 'Refs,Value,Footprint,MPN,Description,Qty,DNP' --group-by Value,Footprint,DNP --ref-range-delimiter "" -o $D/$1_board-bom.csv $1_board.kicad_sch >/dev/null
(cd $D/gerbers && rm -f ../$1_board-gerbers-JLC.zip && "/c/Program Files/KiCad/10.0/bin/python.exe" -c "import zipfile,glob,sys;z=zipfile.ZipFile('../'+sys.argv[1]+'_board-gerbers-JLC.zip','w',zipfile.ZIP_DEFLATED);[z.write(f) for f in sorted(glob.glob('*'))]" $1)
echo "$1: $(ls $D/gerbers | wc -l) gerber/drill files, $(($(wc -l < $D/$1_board-pos.csv)-1)) placements"
