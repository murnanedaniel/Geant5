#!/usr/bin/env bash
# One single-particle run of em_layers_node.sh, inside the image:
#   em_gun.sh <output directory> <events> <em settings> <slice> <particle> <GeV> <side> <eta min> <eta max>
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
q="${5/+/p}"; d="$1/gun_${q/-/m}_$6_$7/s$4"; mkdir -p "$d"
python3 "$here/stack/ddsim_golden.py" --gun "$5" --gun-energy "$6" --gun-eta "$8" "$9" --events "$2" --threads 1 --seed $((7000 + $4)) \
    --output "$d/edm4hep.root" --bench-json "$d/bench.json" --late-limit 25.5 --readout-window 25 --slab-walk both --electron-manager lean --zero-field on --em-settings "$3" > "$d/log.txt" 2>&1
