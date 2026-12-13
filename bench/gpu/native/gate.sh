#!/bin/bash
# Stage read-only EDM and HepMC input on the compute node. The gate reads
# the original full-file digest and verifies each distinct event at readback.
set -eo pipefail
A=$(realpath ..)
W=$(realpath "$A/../..")
pool=$A/pool-${1:?native pool job}
[[ ${SLURM_JOB_ID:-} =~ ^[0-9]+$ ]] || exit 2
O=$A/p3-gate-$SLURM_JOB_ID
mkdir -m 700 -- "$O"
D=$PWD/bench/gpu
cache=$(mktemp -d /tmp/g5gate.XXXXXXXX)
mkdir -- "$O"/{input,results,summaries,g4,audit} "$cache"/{input,g4}
source bench/jobs/env_perlmutter.sh
unset G5_PRELOAD G5_PLUGIN_PATH G5_WINDOW G5_EVENT_ORDER G5_G4_PREFIX G5_DD4HEP_PREFIX
export G5_CML_REPO="$W/wp3/cml"
export G5_CML_SETUP=/global/cfs/cdirs/m4958/usr/danieltm/ColliderML/software/colliderml-prod-v23/scripts/cli/setup_container_env.sh
export G5_CML_MOUNTS=/global/cfs/cdirs/m4958:/pscratch/sd/d/danieltm:$cache
export G5_ANALYSIS_PYTHON=/global/common/software/nersc/pe/conda-envs/26.11.0/python-3.13/nersc-python/bin/python
first=${2:-1008}
export G5_SCRATCH=$O G5_EXTRA_MOUNTS=$A G5_REF_EVENTS=${3:-32} G5_REF_DIGI_THREADS=12
runs=("$first" "$((first+2))" "$((first+4))" "$((first+6))")
subset=""
for r in "${runs[@]}"; do subset="${subset:+$subset,}$r:0-$((G5_REF_EVENTS-1))"; done
export G5_REF_GROUP=native PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 G5_NO_G4DATA=1
source bench/jobs/node_setup.sh
export G5_G4DATA=$G5_WORK/cache/g4data
python3 "$D/native/prepare_gate.py" "$W/wp9" "$pool" "$O" "$cache" "$first" "$G5_REF_EVENTS"
pids=()
for run in "${runs[@]}"; do
  (
    d=$cache/g4/run_$run
    w=$pool/run_$run/production/w000
    ordered=()
    if [[ ${4:-serial} == team ]]; then ordered=(reorder); fi
    inimage python3 "$D/shower/serial.py" "$d/serial.root" "$d/edm4hep.root" "$G5_REF_EVENTS" "$cache/input/$run.hepmc" "${ordered[@]}"
    cp "$d"/{edm4hep.json,edm4hep.root,.done} "$O/g4/run_$run/"
    ln -s "$w/log.txt" "$d/log.txt"
    inimage python3 bench/window/production_check.py "$d" --json "$O/audit/window-$run.json"
    inimage python3 "$D/shower/readback.py" "$w" "$O/audit/hits-$run.json" "$d/edm4hep.root"
  ) > "$O/audit/run_$run.log" 2>&1 &
  pids+=($!)
done
for pid in "${pids[@]}"; do wait "$pid"; done
(
  cd "$A"
  printf '%s\0' "pool-$1"/run_*/production/w000/{contributions-*.bin,edm4hep.root,log.txt} "p3-gate-$SLURM_JOB_ID"/g4/run_*/edm4hep.root |
    xargs -0 -n1 -P8 sha256sum |sort -k2 > "$O/production.sha256"
  sha256sum "$O/production.sha256"
)
# The shared chain uses forced links. Give it only fresh, private run
# directories and the durable copies above so no link ever needs replacing.
mkdir -m 700 -- "$O/reco" "$O/reco/runs"
for run in "${runs[@]}"; do
  unit=$((run - ${G5_REF_UNIT_OFFSET:-1000}))
  dir=$O/reco/runs/$unit
  mkdir -m 700 -- "$dir"
  if [[ -e $dir/edm4hep.root || -L $dir/edm4hep.root ]]; then
    echo "Refusing to replace $dir/edm4hep.root" >&2
    exit 1
  fi
done
bash bench/gate/reference_chain.sh "$O/g4" "$O/reco" "$O/results" "$O/summaries" "$cache/input" "${runs[@]}"
mapfile -t ref < "$O/reference.txt"
rc=0
"$G5_ANALYSIS_PYTHON" bench/gate/physics_gate.py \
  --ref "${ref[@]}" --test "$O"/summaries/run_*.parquet \
  --subset "$subset" --test-produced-by "$1" \
  --result "$O/gate.json" > "$O/gate.log" 2>&1 || rc=$?
[[ $rc == 0 || $rc == 1 || $rc == 2 || $rc == 4 ]] && test -s "$O/gate.json" || exit 3
echo "$rc" > "$O/verdict"
cat "$O/gate.log"
"$G5_ANALYSIS_PYTHON" "$D/shower/verify_gate.py" "$O/gate.json" "$O/verdicts.csv"
"$G5_ANALYSIS_PYTHON" "$D/shower/check_pairs.py" "$O/gate.json" "$O/uncertainties.csv"
