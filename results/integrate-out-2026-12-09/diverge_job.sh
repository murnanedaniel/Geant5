#!/usr/bin/env bash
#SBATCH -A m4958 -C cpu -q debug -N 1 -t 00:30:00 --exclusive -J g5-wp10-div
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp10/runs/walk/slurm-div-%j.out
# N events alone, stock transport (walk off) and walk, with the interaction points logged. DRY=1: one event on the login node.
source /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp10/env_walk.sh
if [ -n "${DRY:-}" ]; then EV="1"; else EV="$(seq -s " " 8 71)"; fi; D=/tmp/g5wp10_diverge_${SLURM_JOB_ID:-dry_$$};  # node-local: about 20 GB of logs that must not go to scratch; they end with the job
 res=$G5_RESULTS/${SLURM_JOB_ID:-dry}; mkdir -p $D $res
cd $G5_REPO_DIR
if [ -z "${DRY:-}" ]; then source bench/jobs/node_setup.sh; set +u; else export G5_G4DATA=$W/wp0/cache/g4data G5_MOUNTS="$G5_WORK:$G5_SCRATCH:$G5_EXTRA_MOUNTS:/tmp"; fi
df -h /tmp | tail -1
# one input file per event: ddsim cannot skip events of this file (slice_inputs of bench/bench.py)
$G5_ANALYSIS_PYTHON - $D $G5_INPUT $EV <<'P' || exit 1
import sys
sys.path.insert(0, "bench")
import bench
d, src, ev = sys.argv[1], sys.argv[2], [int(x) for x in sys.argv[3:]]
bench.slice_inputs([{"input": src, "skip": i, "events": 1, "tag": "in_%d" % i} for i in ev], d)
P
[ ! -e $D/in_0 ] && mkdir -p $D/in_0 && ln -sfn $G5_INPUT $D/in_0/input.hepmc3
cat > $D/run.sh <<'R'
D=$1; shift
n=0; for i in "$@"; do for m in off walk nudge; do
  python3 $G5_REPO/stack/ddsim_golden.py --input $D/in_$i/input.hepmc3 --output $D/${m}_$i.root --events 1 --threads 1 --seed $((1001 + i)) \
     --late-limit 25.5 --slab-walk both --slab-walk-mode $m --slab-walk-log $D/${m}_$i > $D/${m}_$i.log 2>&1 &
done; n=$((n + 1)); [ $((n % 32)) -ne 0 ] || wait; done; wait
R
stack/run_in_image.sh bash $D/run.sh $D $EV
set -- $EV; ok=$(cat $D/*.log | grep -c "G5_DDSIM_DONE rc=0"); echo "runs that ended well: $ok of $((3 * $#))"; [ $ok = $((3 * $#)) ] || exit 1
for m in walk nudge; do
  $G5_ANALYSIS_PYTHON bench/telemetry/slab_walk_divergence.py $D --events $EV --arm $m --json $res/divergence_$m.json > $res/divergence_$m.txt; tail -1 $res/divergence_$m.txt
done
$G5_ANALYSIS_PYTHON bench/telemetry/slab_walk_jumps.py $res/divergence_walk.json $res/divergence_nudge.json --json $res/jumps.json | tee $res/jumps.txt
free -g | sed -n 2p; df -h /tmp | tail -1
