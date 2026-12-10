#!/usr/bin/env bash
# One node: census B + RNG premise (16 events), and HCal slab trace (64 events), side by side.
#   job_census.sh          run (inside an allocation)
#   DRY=1 job_census.sh    check inputs, tools and argument parsing on the login node
set -uo pipefail
source /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp10/env_wp10.sh
R=$W/wp10/Geant5
export G5_PLUGIN_PATH=$W/wp10/install/benchplugin
export G5_MOUNTS="$W/wp0/data/golden:$W/wp10/install:$PSCRATCH/geant5_wp10"
D=$PSCRATCH/geant5_wp10/census_${SLURM_JOB_ID:-dry}
mkdir -p $D
for f in "$G5_INPUT" "$G5_PLUGIN_PATH/libGeant5Bench.so" "$R/stack/ddsim_golden.py" "$R/bench/telemetry/slab_bound.py"; do
  [ -s "$f" ] || { echo "MISSING $f"; exit 2; }
done
run() { "$R/stack/run_in_image.sh" python3 "$R/stack/ddsim_golden.py" --input "$G5_INPUT" --seed 1001 "$@"; }
if [ "${DRY:-0}" = 1 ]; then
  "$R/stack/run_in_image.sh" bash -c "python3 $R/stack/ddsim_golden.py -h" > $D/help.txt 2>&1
  for o in --range-census --slab-trace-regions --slab-trace-every; do grep -q -- "$o" $D/help.txt || { echo "option $o missing"; exit 3; }; done
  echo "dry run ok"; exit 0
fi
srun -N1 -n1 -c 64 --cpu-bind=cores --exact bash -c "$(declare -f run); R=$R; export G5_INPUT=$G5_INPUT; \
  run --output $D/census.root --events 16 --threads 16 --range-census $D/census --range-census-rng-every 16 > $D/census.log 2>&1" &
srun -N1 -n1 -c 160 --cpu-bind=cores --exact bash -c "$(declare -f run); R=$R; export G5_INPUT=$G5_INPUT; \
  run --output $D/slab.root --events 64 --threads 64 --slab-trace $D/hcal_trace --slab-trace-every 32 \
  --slab-trace-regions HCalBarrelRegion,HCalEndcapRegion > $D/slab.log 2>&1" &
wait
grep -h G5_DDSIM_DONE $D/*.log
rm -f $D/*.root
echo "census job ended"
