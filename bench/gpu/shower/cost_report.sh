#!/bin/bash
# Use an existing CPU allocation after the replay process has finished.
set -euo pipefail
A=$(realpath ..)
D=bench/gpu/shower
pool=pool-${1:?diagnosis job}
O=diagnosis-$1
export PYTHONDONTWRITEBYTECODE=1
python3 "$D/diagnose_cost.py" "$A/$pool" "$A/pool-63093249" "$A/$O"
cd "$A"
sha256sum "$pool"/{settings,libraries,gpu.csv,timing.json} "$pool"/timing/w*/{bench.json,edm4hep.root,log.txt,contributions-*.bin} > "$O/manifest.sha256"
sha256sum "$O/manifest.sha256"
