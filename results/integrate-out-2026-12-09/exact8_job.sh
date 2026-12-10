#!/usr/bin/env bash
#SBATCH -A m4958 -C cpu -q debug -N 1 -t 00:30:00 --exclusive -J g5-wp10-ex8
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp10/runs/walk/slurm-ex8-%j.out
# exact8_job.sh [last event]: golden events 0 to 7 alone, image build: every prediction of the walk against the stock step
# (shadow mode, bit by bit), and whole events of the walk against stock, with and without the 25.5 ns limit.
source /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp10/env_walk.sh
EV="$(seq -s " " ${FIRST:-0} ${1:-7})"; D=/tmp/g5wp10_ex8_${SLURM_JOB_ID:-${DRY:-dry}}; res=$G5_RESULTS/exact8_${SLURM_JOB_ID:-${DRY:-dry}}; mkdir -p $D $res
cd $G5_REPO_DIR; export G5_PLUGIN_PATH=$W/wp10/install/exact4; { git rev-parse HEAD; git status --short; sha256sum $G5_PLUGIN_PATH/*.so; } | tee $res/code.txt
if [ -z "${DRY:-}" ]; then source bench/jobs/node_setup.sh; set +u; else export G5_G4DATA=$W/wp0/cache/g4data G5_MOUNTS="$G5_WORK:$G5_SCRATCH:$G5_EXTRA_MOUNTS:/tmp"; fi
$G5_ANALYSIS_PYTHON - $D $G5_INPUT $EV <<'P' || exit 1
import sys
sys.path.insert(0, "bench")
import bench
d, src, ev = sys.argv[1], sys.argv[2], [int(x) for x in sys.argv[3:]]
bench.slice_inputs([{"input": src, "skip": i, "events": 1, "tag": "in_%d" % i} for i in ev], d)
P
[ ! -e $D/in_0 ] && mkdir -p $D/in_0 && ln -sfn $G5_INPUT $D/in_0/input.hepmc3
cat > $D/run.sh <<'R'
D=$1; shift; L="--late-limit 25.5"; B="--slab-walk both"
ARMS=" ${ARMS:-stock walk walkg walkn shadow stock25 walk25 walkg25 walkn25 shadow25} "   # a login node has no memory for all ten at once
go() { tag=$1; i=$2; shift 2; [[ "$ARMS" = *" $tag "* ]] || return 0; python3 $G5_REPO/stack/ddsim_golden.py --input $D/in_$i/input.hepmc3 --output $D/${tag}_$i.root --events 1 --threads 1 --seed $((1001 + i)) "$@" > $D/${tag}_$i.log 2>&1; }
for i in "$@"; do
  go stock $i & go walk $i $B & go walkg $i --slab-walk gamma & go walkn $i --slab-walk neutron & go shadow $i $B --slab-walk-mode shadow &
  go stock25 $i $L & go walk25 $i $L $B & go walkg25 $i $L --slab-walk gamma & go walkn25 $i $L --slab-walk neutron & go shadow25 $i $L $B --slab-walk-mode shadow &
done; wait
for i in "$@"; do for t in walk walkg walkn shadow walk25 walkg25 walkn25 shadow25; do r=stock; [[ $t = *25 ]] && r=stock25; [[ "$ARMS" = *" $t "* ]] || continue
  ( echo "event $i $t $(python3 $G5_REPO/bench/gate/bitwise.py compare $D/${r}_$i.root $D/${t}_$i.root --json $D/cmp_${t}_$i.json | tail -1)" > $D/cmp_${t}_$i.txt ) &
done; done; wait
R
stack/run_in_image.sh env ${ARMS:+ARMS="$ARMS"} bash $D/run.sh $D $EV
set -- $EV; echo "runs that ended well: $(cat $D/*.log | grep -c "G5_DDSIM_DONE rc=0") of $(($(echo ${ARMS:-1 2 3 4 5 6 7 8 9 10} | wc -w) * $#))" | tee $res/summary.txt
cat $D/cmp_*.txt | sort -k3,3 -k2,2n > $res/compare.txt; cp $D/cmp_*.json $res/
awk '{n[$3" "$4]++} END {for (k in n) print k, n[k]}' $res/compare.txt | sort | tee -a $res/summary.txt
grep -H "G5_SLAB_SHADOW\|G5_SLAB_WALK [gn].*tracks\|G5_WINDOW" $D/*.log | sed "s#$D/##" > $res/counts.txt
$G5_ANALYSIS_PYTHON - $res/counts.txt <<'P' | tee -a $res/summary.txt
import re, sys
from collections import defaultdict
tot = defaultdict(lambda: defaultdict(float))
for l in open(sys.argv[1]):
    m = re.match(r"(shadow\w*?)_\d+\.log:G5_SLAB_SHADOW (\w+) (.*)", l)
    if not m: continue
    last = ""
    for k, v in re.findall(r"(\w+)=(\S+)", m.group(3)):
        if k == "missed": k = last + "_missed"
        last = k; t = tot[m.group(1), m.group(2)]
        t[k] = max(t[k], float(v)) if k.startswith("max") else t[k] + float(v)
for k, t in sorted(tot.items()): print("SHADOW", *k, " ".join("%s=%g" % (a, b) if a.startswith("max") else "%s=%d" % (a, b) for a, b in t.items()))
P
n=$(grep -c "BIT-IDENTICAL$" $res/compare.txt); bad=$(grep "^SHADOW" $res/summary.txt | grep -cE "(differ_[a-z_]*|[a-z_]*missed|stock_not_there)=[1-9]"); sh=$(grep -c "^SHADOW" $res/summary.txt)
echo "identical comparisons: $n of $((8 * $#)); shadow lines with a difference: $bad of $sh"; echo "job done"
[ $n = $((8 * $#)) ] && [ $bad = 0 ] && [ $sh = 4 ]
