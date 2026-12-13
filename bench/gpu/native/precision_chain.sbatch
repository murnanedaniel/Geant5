#!/bin/bash
#SBATCH -J g5-p3-precision
#SBATCH -A m4958
#SBATCH -C cpu
#SBATCH -q regular
#SBATCH -N 1
#SBATCH -t 00:35:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-precision-%j.out
set -eo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
O=$A/p3-precision-$SLURM_JOB_ID
mkdir "$O"
source bench/jobs/env_perlmutter.sh
unset G5_PRELOAD G5_PLUGIN_PATH G5_RUN_ARGS G5_RUN_ENV G5_G4_PREFIX G5_DD4HEP_PREFIX G5_PHASES_DIR
export G5_SCRATCH=$O G5_EXTRA_MOUNTS="$A" G5_NO_G4DATA=1 PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
source bench/jobs/node_setup.sh
set -euo pipefail
export G5_G4DATA=$G5_WORK/cache/g4data
export G5_CML_REPO=$G5_FROZEN/collider G5_CML_SETUP=$G5_FROZEN/collider/scripts/cli/setup_container_env.sh
export G5_CML_MOUNTS=$G5_FROZEN:$O
ana=/global/common/software/nersc/pe/conda-envs/26.11.0/python-3.13/nersc-python/bin/python
input=/pscratch/sd/d/danieltm/geant5_gate/ref/input/1032.hepmc
variant=parents
if [[ $# == 0 ]]; then
  gpu=$A/p3-coupled-63122070
  cpu=$A/p3-draws-63121311
  audit=$A/p3-drawcheck-63122092
else
  [[ $# == 2 && $1 =~ ^[0-9]+$ && $2 =~ ^[0-9]+$ ]]
  variant=placebo
  gpu=$A/p3-coupled-$1
  cpu=$A/p3-draws-63122001
  audit=$A/p3-drawcheck-$2
  test "$(cat "$gpu/link")" = photonlink
  cmp "$audit/checked.sha256" "$cpu/files.sha256"
  for arm in ordinary independent placebo consume; do
    test -s "$audit/$arm-link.json"
    grep -Fq "  p3-coupled-$1/$arm/w000/edm4hep.root" "$audit/large.sha256"
  done
fi
test -s "$audit/sources.json"
cmp <(head -1 "$gpu/inputs") <(sha256sum "$input")
cp "$input" "$O/1032.hepmc"
cmp "$input" "$O/1032.hepmc"
input=$O/1032.hepmc
chmod a-w "$input"
(
  cd "$A"
  grep 'record/production/w000/edm4hep.root$' "$cpu/large.sha256" > "$O/inputs"
  grep 'edm4hep.root$' "$audit/large.sha256" >> "$O/inputs"
  test "$(wc -l < "$O/inputs")" = 5
  sha256sum -c "$O/inputs"
)
pilot() {
  local arm=$1 directory=$O/$1 origin=$gpu/$1/w000/edm4hep.root
  if [[ $arm == record ]]; then origin=$cpu/record/production/w000/edm4hep.root; fi
  mkdir -p "$directory/runs/32"
  inimage python3 -B bench/gpu/shower/serial.py "$origin" "$directory/runs/32/edm4hep.root" 32 "$input" reorder
  for stage in digi pandora tables; do
    case "$stage" in
      digi) options=(--set threads=12) ;;
      pandora) options=(--set work_root="$directory/pwork" --set merge_slices=false --set processes=8) ;;
      tables) options=() ;;
    esac
    cfg=$directory/$stage.yaml
    python3 -B bench/chain/make_config.py "$stage" --runs-dir "$directory/runs" --events-per-run 32 --runs 1 --out "$cfg" "${options[@]}"
    python3 -B bench/chain/stage.py "$stage" --runs-dir "$directory/runs" --config "$cfg" --units 32 \
      --concurrency 1 --events-per-unit 32 --network none --work "$directory/work_$stage" \
      --result "$directory/$stage.json" --label "development precision $stage $arm"
  done
  "$ana" -B bench/gate/event_summary.py "$directory/runs/32" --run 1032 --hepmc "$input" --expect-events 32 -o "$directory/run_1032.parquet"
}
pids=()
for arm in record ordinary independent "$variant" consume; do
  pilot "$arm" > "$O/$arm.log" 2>&1 &
  pids+=($!)
done
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
if ((rc)); then exit 1; fi
(cd "$O" && sha256sum */runs/32/edm4hep.root */run_1032.parquet > large.sha256)
"$ana" -B bench/gpu/native/precision_chain.py "$O" "$audit/summary.json"
