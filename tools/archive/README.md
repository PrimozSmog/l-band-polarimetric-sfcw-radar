# Archived scripts - do not re-run

Scripts from the single-polarization base project that do not apply to this project's boards:

- `rx_j7_flip_labels.py`, `rx_jp1_labels.py`: silkscreen fixes for the base RX board (J7 flip, JP1 labels).
- `route/route_rx.py`: router of the base RX board. The dual-RX board uses `tools/route/route_rxp.py`.

Kept for reference only. Paths inside them assume they live in `tools/`.
- `gen_tx_schematic.py`: generator of the base TX sheet. The polarimetric TX sheet is the base sheet (copied
  from the base project) + `tools/edit_tx_pol.py`.
