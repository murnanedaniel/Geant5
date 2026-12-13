#!/bin/bash
# Resume only table conversion and event matching. Use the same decoded
# simulation files as check_production.sh. Keep converted files on CFS.
set -eo pipefail
A=$(realpath ..)
W=$(realpath "$A/../..")
cache=${1:?node cache directory}
source_job=${2:?chain job}
pool_job=${3:?GPU job}
src=$A/chain-$source_job
O=$A/chain-$SLURM_JOB_ID-local
input=/pscratch/sd/d/danieltm/geant5_gate/ref/input
mkdir -p "$O"/{reco/runs,results,summaries}
source bench/jobs/env_perlmutter.sh
unset G5_PRELOAD G5_PLUGIN_PATH G5_WINDOW G5_EVENT_ORDER G5_G4_PREFIX G5_DD4HEP_PREFIX
export G5_CML_REPO="$W/wp3/cml"
export G5_CML_SETUP=/global/cfs/cdirs/m4958/usr/danieltm/ColliderML/software/colliderml-prod-v23/scripts/cli/setup_container_env.sh
export G5_CML_MOUNTS=/global/cfs/cdirs/m4958:/pscratch/sd/d/danieltm:$cache
export G5_ANALYSIS_PYTHON=/global/common/software/nersc/pe/conda-envs/26.11.0/python-3.13/nersc-python/bin/python
export G5_SCRATCH=$O G5_NO_G4DATA=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
source bench/jobs/node_setup.sh
ln -s "$src/g4" "$O/g4"
cp "$src/reference.txt" "$O/reference.txt"
for u in 0 4; do
  python3 -c 'import json,sys;assert json.load(open(sys.argv[1]))["rc"]==0' "$src/results/work_tables_gproduction/units/$u.cpu.json"
  ln -s "$src/reco/runs/$u" "$O/reco/runs/$u"
done
for u in 2 6; do
  r=$((1000+u))
  d=$O/reco/runs/$u
  mkdir "$d"
  test -s "$cache/$r.root"
  sha256sum "$cache/$r.root" >> "$O/inputs.sha256"
  ln -s "$cache/$r.root" "$d/edm4hep.root"
  for file in reco_parts pandora_slices.json particles.root particles tracks tracker_simhits tracker_hits truth_tracks; do
    test -e "$src/reco/runs/$u/$file"
    ln -s "$src/reco/runs/$u/$file" "$d/$file"
  done
done
python3 bench/chain/make_config.py tables --runs-dir "$O/reco/runs" --events-per-run 64 --runs 4 \
 --out "$O/results/cfg_tables.yaml"
python3 bench/chain/stage.py tables --runs-dir "$O/reco/runs" --config "$O/results/cfg_tables.yaml" \
 --units 2,6 --concurrency 2 --events-per-unit 64 --work "$O/results/conversion" \
 --result "$O/results/tables.json" --label 'repeated reads from node cache'
python3 -c 'import json,sys; assert json.load(open(sys.argv[1]))["units_ok"]==2' "$O/results/tables.json"
pids=()
for r in 1000 1002 1004 1006; do
  u=$((r-1000))
  if [[ $u == 2 || $u == 6 ]]; then
    ln -sfn "$src/g4/run_$r/edm4hep.root" "$O/reco/runs/$u/edm4hep.root"
  fi
  "$G5_ANALYSIS_PYTHON" bench/gate/event_summary.py "$O/reco/runs/$u" --run "$r" \
    --hepmc "$input/$r.hepmc" --expect-events 64 -o "$O/summaries/run_$r.parquet" &
  pids+=($!)
done
for pid in "${pids[@]}"; do wait "$pid"; done
mapfile -t ref < "$O/reference.txt"
rc=0
"$G5_ANALYSIS_PYTHON" bench/gate/physics_gate.py \
  --ref "${ref[@]}" --test "$O"/summaries/run_*.parquet \
  --subset '1000:0-63,1002:0-63,1004:0-63,1006:0-63' --test-produced-by "$pool_job" \
  --result "$O/gate.json" > "$O/gate.log" 2>&1 || rc=$?
[[ $rc == 0 || $rc == 1 || $rc == 2 || $rc == 4 ]] && test -s "$O/gate.json" || exit 3
echo "$rc" > "$O/verdict"
cat "$O/gate.log"
