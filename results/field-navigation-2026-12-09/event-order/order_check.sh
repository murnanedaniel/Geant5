#!/usr/bin/env bash
# order_check.sh <a1|a2|ref> : batch 2 of the null-field gate with the events sorted before digitisation.
#   a1, a2: two attempts, Geant4 with the null field and the chain. ref: the chain on the stored stock Geant4 files,
#   and on run 1024 the check that sorting changes no event and that one pass equals two.
#SBATCH -J g5-wp9-order
#SBATCH -o order-%j.out
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp9; source $W/env_wgate.sh; unset G5_STEERING_ARGS
arm=${1:?arm}; runs=(1024 1026 1028 1030 1032 1034); v=pgo-tlsp-name-tbbmalloc-w25-null; res=$G5_RESULTS/order_check/$arm
case $arm in a1|a2|ref) ;; *) echo "arm is a1, a2 or ref"; exit 2;; esac
export G5_WINDOW_BIN=$W/runs/sorted_window.sh
new=$W/cache/window_order/bin/readout_window; old=$W/cache/window/readout_window; code=$W/order
for f in "$G5_WINDOW_BIN" $new $old "$G5_PLUGIN_PATH/libGeant5Bench.so" "$G5_CML_SETUP" "$G5_G4DATA_SRC" "$G5_ANALYSIS_PYTHON" $code/bench/chain/fingerprint.py "$G5_BUILD_CACHE/pgo-tls-name-$G5_WINDOW_BUILD_KEY.tar" "$G5_BUILD_CACHE/pgo-tls-name-$G5_WINDOW_BUILD_KEY-mt.tar"; do [ -s "$f" ] || { echo "missing $f"; exit 2; }; done
for r in "${runs[@]}"; do for f in "$G5_REF_INPUT/$r.hepmc" "$G5_WINDOW_REF_G4/run_$r/edm4hep.root" "$G5_WINDOW_REF_SUMMARIES/run_$r.parquet"; do [ -s "$f" ] || { echo "missing $f"; exit 2; }; done; done
[ ! -e "$res" ] || { echo "$res exists"; exit 2; }
[ "${G5_CHECK_ONLY:-0}" = 1 ] && { echo "checks passed for $arm"; exit 0; }
mkdir -p "$res"; cp $W/runs/sorted_window.sh $W/runs/order_check.sh "$res/"
export G5_EXTRA_MOUNTS="${G5_EXTRA_MOUNTS:+$G5_EXTRA_MOUNTS:}$G5_SCRATCH:$G5_WINDOW_REF_G4" G5_CML_MOUNTS="$G5_CML_MOUNTS:/tmp"
export G5_SCRATCH=/tmp/g5order_${SLURM_JOB_ID:?}; mkdir -p $G5_SCRATCH
if [ $arm = ref ]; then
    chain=$G5_SCRATCH/chain
    bash $G5_REPO_DIR/bench/gate/reference_chain.sh "$G5_WINDOW_REF_G4" $chain "$res/chain" "$res/summaries" "$G5_REF_INPUT" "${runs[@]}" > "$res/chain.log" 2>&1; rc=$?
else
    chain=$G5_SCRATCH/window_gate/cand_chain
    bash $G5_REPO_DIR/bench/jobs/window_gate_node.sh "$res" $v "${runs[@]}"; rc=$?
    for r in "${runs[@]}"; do gzip -c $G5_SCRATCH/window_gate/cand_g4/run_$r/ddsim.log > "$res/ddsim_$r.log.gz"; done
fi
echo "$(date +%T) chain rc=$rc"; df -h /tmp | tail -1
for r in "${runs[@]}"; do u=$chain/runs/$((r - 1000)); cp $u/window.json "$res/window_$r.json"; cp $u/edm4hep.tmp.root.order.json "$res/order_$r.json"; done
source $G5_REPO_DIR/bench/jobs/node_setup.sh
dirs=(); for r in "${runs[@]}"; do dirs+=($chain/runs/$((r - 1000))); done
inimage python3 $code/bench/chain/fingerprint.py make "${dirs[@]}" --root $chain/runs -o "$res/fp.json.gz" --workers 48 2>&1 | grep -vi warning | tail -5
if [ $arm = ref ]; then inimage bash $W/runs/order_same.sh $G5_WINDOW_REF_G4/run_1024/edm4hep.root $G5_SCRATCH/check "$res" 2>&1 | grep -E "IDENTICAL|DIFFERENT|entries|rror"; fi
[ $rc = 0 ] && date > "$res/ok"; echo "$(date +%T) $arm rc=$rc"; exit $rc
