#!/bin/bash
# Recheck one run with both ROOT inputs staged locally. The event summaries
# stay fixed. check_files.py compares the SHA256 of each gate input.
set -eo pipefail
A=$(realpath ..)
W=$(realpath "$A/../..")
cache=${1:?node cache}
source_job=${2:?reconstruction}
src=$A/chain-$source_job
O=$src-audit
mkdir -p "$O"/{reco/runs/2,results}
source bench/jobs/env_perlmutter.sh
unset G5_PRELOAD G5_PLUGIN_PATH G5_WINDOW G5_EVENT_ORDER
export G5_CML_REPO="$W/wp3/cml"
export G5_CML_SETUP=/global/cfs/cdirs/m4958/usr/danieltm/ColliderML/software/colliderml-prod-v23/scripts/cli/setup_container_env.sh
export G5_CML_MOUNTS=/global/cfs/cdirs/m4958:/pscratch/sd/d/danieltm:$cache
export G5_SCRATCH=$O G5_NO_G4DATA=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
source bench/jobs/node_setup.sh
ln -s "$src/g4" "$O/g4"
ln -s "$src-paired/summaries" "$O/summaries"
ln -s "$src-paired/gate.json" "$O/gate.json"
for unit in 0 4 6; do ln -s "$src-local/reco/runs/$unit" "$O/reco/runs/$unit"; done
d=$O/reco/runs/2
ln -s "$cache/1002.root" "$d/edm4hep.root"
ln -s "$cache/particles-2.root" "$d/particles.root"
for name in reco_parts pandora_slices.json particles tracks tracker_simhits tracker_hits truth_tracks; do
  ln -s "$src/reco/runs/2/$name" "$d/$name"
done
python3 bench/chain/make_config.py tables --runs-dir "$O/reco/runs" --events-per-run 64 --runs 4 --out "$O/results/cfg.yaml"
python3 bench/chain/stage.py tables --runs-dir "$O/reco/runs" --config "$O/results/cfg.yaml" \
  --units 2 --concurrency 1 --events-per-unit 64 --work "$O/results/conversion" \
  --result "$O/results/tables.json" --label 'readback of both cached inputs'
python3 -c 'import json,sys; assert json.load(open(sys.argv[1]))["units_ok"]==1' "$O/results/tables.json"
ln -sfn "$src/reco/runs/2/particles.root" "$d/particles.root"
ln -sfn "$src/g4/run_1002/edm4hep.root" "$d/edm4hep.root"
