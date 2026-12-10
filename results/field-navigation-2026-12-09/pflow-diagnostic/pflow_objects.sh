#!/usr/bin/env bash
#SBATCH -J g5-wp9-pobj
#SBATCH -o pobj-%j.out
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp9; source $W/env_wgate.sh; unset G5_PLUGIN_PATH G5_STEERING_ARGS
export G5_G4DATA=$G5_LAB/wp0/cache/g4data G5_MOUNTS=$G5_LAB:/pscratch/sd/d/danieltm
r=$PSCRATCH/geant5_gate/ref/chain t=$PSCRATCH/geant5_wp9/field_chain_nullfield; R="1000 1002 1004 1006 1008 1010 1012 1014"; [ "${1:-}" = dry ] && R=0000
s=$W/results/gate2-nullfield/summaries rs=$G5_LAB/gate/summaries/reference_102400.parquet
for u in 0 2 4 6 8 10 12 14; do for c in $r $t; do for x in pfos tracksummary_ambi.root; do [ -e $c/runs/$u/$x ] || { echo "missing $c/runs/$u/$x"; exit 1; }; done; done; done
ls $s/run_1000.parquet $rs || exit 1
if [ "${1:-}" = dry ]; then $W/fieldpr/stack/run_in_image.sh python3 -c 'import uproot,pandas,pyarrow;print("imports ok")'; exit; fi
$W/fieldpr/stack/run_in_image.sh python3 $W/fieldpr/bench/pflow_outliers.py objects --ref-chain $r --test-chain $t --ref-summaries $rs --test-summaries $s --runs $R -o $W/fieldpr/results/field-navigation-2026-12-09/pflow-diagnostic/objects_8_runs.json
