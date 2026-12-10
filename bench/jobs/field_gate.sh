#!/usr/bin/env bash
# WP9 field changes on the profile-guided build, one node: paired timing of three arms (the
# build alone, G5_NULL_FIELD, G5_NULL_FIELD with G5_UNIFORM_FIELD), then the physics gate of
# the third arm on a few reference runs (docs/benchmarks/physics_gate.md).
#
#   source bench/jobs/env_perlmutter.sh     # plus G5_REPO_DIR, G5_REF_INPUT, the chain settings G5_CML_*
#   G5_PGO_TARS="<pgo tar> <pgo -mt tar>" G5_NULL_FIELD=<prefixes> G5_UNIFORM_FIELD=<stepper:prefixes> G5_GRID_RUNS="1000 1002 ..." \
#   G5_REF_SUMMARIES=<reference parquet> sbatch -A m4958 -q regular -C cpu -N 1 -t 01:45:00 \
#       bench/jobs/field_gate.sh <result dir>
#
#   1. unpacks the profile-guided Geant4 and the DD4hep with the per-event seeding patch
#      (build cache of bench/jobs/buildopt_role.sh), builds bench/plugin against them
#   2. timing: three pools of 32 one-thread processes x 8 golden events on interleaved cores
#      (bench/paired_timing.py)
#   3. gate: the runs G5_GRID_RUNS with the changes of G5_GATE_ARM (nullfield or nullhelix), 1,280 events each, same generator
#      files and seeds as the reference; chain; summaries; bench/gate/physics_gate.py
#SBATCH -J g5-wp9-field
#SBATCH -o field-%j.out
set -uo pipefail
res="${1:?result dir}"
: "${G5_NULL_FIELD:?}" "${G5_UNIFORM_FIELD:?}" "${G5_PGO_TARS:?}" "${G5_GRID_RUNS:?}" "${G5_REF_INPUT:?}" "${G5_REF_SUMMARIES:?}" "${G5_ANALYSIS_PYTHON:?}"
for f in $G5_PGO_TARS "$G5_REF_SUMMARIES"; do [ -e "$f" ] || { echo "missing $f"; exit 2; }; done
for r in $G5_GRID_RUNS; do [ -s "$G5_REF_INPUT/$r.hepmc" ] || { echo "missing $G5_REF_INPUT/$r.hepmc"; exit 2; }; done
arm="${G5_GATE_ARM:-nullhelix}"     # the change the gate tests: nullfield or nullhelix
case "$arm" in
    nullfield) steer="--null-field $G5_NULL_FIELD"; want=1 ;;
    nullhelix) steer="--null-field $G5_NULL_FIELD --uniform-field $G5_UNIFORM_FIELD"; want=2 ;;
    *) echo "unknown G5_GATE_ARM $arm"; exit 2 ;;
esac
[ "${G5_CHECK_ONLY:-0}" = 1 ] && { echo "checks passed"; exit 0; }
source "${G5_REPO_DIR:?export G5_REPO_DIR (sbatch copies the script)}/bench/jobs/node_setup.sh"
scr="$G5_SCRATCH/${SLURM_JOB_ID:-nojob}/field"
mkdir -p "$res" "$scr" /tmp/g5install
for t in $G5_PGO_TARS; do tar -xf "$t" -C /tmp/g5install || exit 3; done
export G5_G4_PREFIX=/tmp/g5install/bo-pgo-g4 G5_DD4HEP_PREFIX=/tmp/g5install/bo-pgo-dd4hepmt
[ -d "$G5_G4_PREFIX" ] && [ -d "$G5_DD4HEP_PREFIX" ] || { echo "unexpected tar layout"; ls /tmp/g5install; exit 3; }
plug=/tmp/g5install/wp9plugin
inimage bash "$G5_REPO_DIR/bench/plugin/build.sh" "$plug" > "$res/build_plugin.log" 2>&1 || { echo "plugin build failed"; tail "$res/build_plugin.log"; exit 3; }
export G5_PLUGIN_PATH="$plug"
stamp "profile-guided stack ready, commit $G5_GIT_COMMIT"

cd "$scr"
arms="${G5_TIMING_ARMS:-pgo nullfield nullhelix}"
if [ "${G5_TIMING:-1}" = 1 ]; then
k=0
for v in $arms; do
    cl="$(for c in $(seq 0 47) $(seq 64 111); do [ $((c % 3)) = $k ] && printf "%s," $c; done)"; cl="${cl%,}"
    extra=(); [ "$v" != pgo ] && extra=(--null-field "$G5_NULL_FIELD")
    [ "$v" = nullhelix ] && extra+=(--uniform-field "$G5_UNIFORM_FIELD")
    bench throughput --input "$G5_INPUT" --result "$res/pool_$v.json" --out-dir "$scr/$v" \
        --keep-output --procs 32 --threads 1 --events-per-proc 8 --seed 1001 --pin compact --core-list "$cl" \
        ${extra[@]+"${extra[@]}"} --label "WP9 pgo pool $v" > "$res/pool_$v.log" 2>&1 &
    k=$((k + 1))
done
wait
for v in $arms; do
    n=$(grep -l "G5_DDSIM_DONE rc=0" "$scr/$v"/w*/log.txt | wc -l)
    [ "$n" = 32 ] || { echo "arm $v: only $n of 32 workers ended well, no timing and no gate"; exit 4; }
done
for v in $arms; do
    mkdir -p "$res/plugin_$v" && for d in "$scr/$v"/*/; do cp "$d/bench.json" "$res/plugin_$v/$(basename "$d").json"; done
    grep -h G5_LIBS "$scr/$v/w000/log.txt" | head -1
done
for pair in "pgo nullfield" "pgo nullhelix" "nullfield nullhelix"; do
    set -- $pair
    case " $arms " in *" $1 "*) ;; *) continue ;; esac
    case " $arms " in *" $2 "*) ;; *) continue ;; esac
    inimage python3 "$G5_REPO_DIR/bench/paired_timing.py" "$res/plugin_$1" "$res/plugin_$2" \
        --json "$res/paired_$1_vs_$2.json" > "$res/paired_$1_vs_$2.txt" 2>&1
    stamp "timing $1 vs $2"; grep -E "ratio_of_sums|mean_log|stderr" "$res/paired_$1_vs_$2.txt"
done
grep -h "G5_UNIFORM" "$scr/nullhelix/w000/log.txt" | head -2
fi
[ "${G5_GATE:-1}" = 1 ] || { stamp "timing only, ended"; exit 0; }

n=$(echo $G5_GRID_RUNS | wc -w)
g4="$G5_SCRATCH/${SLURM_JOB_ID:-nojob}/g4_$arm"
G5_STEERING_ARGS="$steer" bash "$G5_REPO_DIR/bench/gate/reference_g4.sh" "$G5_REF_INPUT" "$g4" \
    $((256 / n)) 1280 $G5_GRID_RUNS > "$res/g4.log" 2>&1
rc=$?; stamp "Geant4 stage rc=$rc"
[ "$rc" = 0 ] || { cat "$res/g4.log"; exit 5; }
# Every run must state each field change in its log; otherwise the gate would test the plain build.
for r in $G5_GRID_RUNS; do
    got=$(grep -hoE "G5_NULLFIELD set ECalBarrel|G5_UNIFORM set [1-9]" "$g4/run_$r/ddsim.log" | sort -u | cut -d" " -f1 | uniq | wc -l)
    [ "$got" = "$want" ] || { echo "run $r: $got of $want field changes applied, no gate"; exit 6; }
done
stamp "field changes of arm $arm applied in all $n runs"
G5_REF_GROUP="$arm" bash "$G5_REPO_DIR/bench/gate/reference_chain.sh" "$g4" "$G5_SCRATCH/${SLURM_JOB_ID:-nojob}/chain_$arm" "$res/chain" \
    "$res/summaries" "$G5_REF_INPUT" $G5_GRID_RUNS > "$res/chain.log" 2>&1
rc=$?; stamp "chain stage rc=$rc"
[ "$rc" = 0 ] || { tail -20 "$res/chain.log"; exit 7; }
subset="$(for r in $G5_GRID_RUNS; do printf "%s:0-1279," "$r"; done)"
"$G5_ANALYSIS_PYTHON" "$G5_REPO_DIR/bench/gate/physics_gate.py" --ref "$G5_REF_SUMMARIES" --test "$res/summaries" \
    --subset "${subset%,}" --test-produced-by "$SLURM_JOB_ID" --result "$res/gate.json" > "$res/gate.txt" 2>&1
rc=$?; echo "gate exit code $rc"; tail -20 "$res/gate.txt"
# A verdict is a completed measurement, also with quantities that fail. Without the result file the gate did not run.
[ -s "$res/gate.json" ] || { echo "no gate result"; exit 8; }
stamp "field gate job ended"
