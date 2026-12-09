#!/usr/bin/env bash
# Geant4 on one node of the physics gate reference (docs/benchmarks/physics_gate.md).
#   reference_g4.sh <input dir> <output dir> <threads per run> <events per run> <run id>...
# One ddsim process per run id, all at once, in one container. Run <id> reads <input dir>/<id>.hepmc from its
# first event and runs with seed <id>. With the DD4hep seeding patch (G5_DD4HEP_PREFIX) the random stream of an
# event depends on the seed and the position of the event in its file only, so any run can be repeated alone.
#
# A run counts as done only if its marker names this seed, event count, thread count and commit, and ddsim
# reported that number of events. Such a run is skipped, so the script can be started again after a time limit.
# Any other marker is stale: the run is made again. The exit code is the number of runs that are not done.
in="${1:?input dir}"; out="${2:?output dir}"; threads="${3:?threads}"; events="${4:?events}"
shift 4
source "$(dirname "${BASH_SOURCE[0]}")/../jobs/node_setup.sh"
mkdir -p "$out"
stamp "reference Geant4: runs $*, $threads threads each, dd4hep ${G5_DD4HEP_PREFIX:-image}, commit $G5_GIT_COMMIT"
t0=$(date +%s.%N)
inimage bash -c '
in=$1; out=$2; threads=$3; events=$4; shift 4
mark="seed=%s events=$events threads=$threads commit=$G5_GIT_COMMIT"
pids=(); ids=()
for r in "$@"; do
    d=$out/run_$r
    want=$(printf "$mark" $r)
    if [ -f $d/.done ] && [ "$(cat $d/.done)" = "$want" ] && [ -s $d/edm4hep.root ]; then continue; fi
    mkdir -p $d
    rm -f $d/.done $d/run.json
    (
        t=$(date +%s.%N)
        python3 $G5_REPO/stack/ddsim_golden.py --input $in/$r.hepmc --output $d/edm4hep.root \
            --events $events --threads $threads --seed $r > $d/ddsim.log 2>&1
        rc=$?
        got=$(grep -o "G5_DDSIM_DONE rc=0 .* events=[0-9]*" $d/ddsim.log | tail -1 | sed "s/.*events=//")
        [ $rc -eq 0 ] && [ "$got" != "$events" ] && rc=90
        printf "{\"run\": %s, \"seed\": %s, \"events\": %s, \"events_done\": \"%s\", \"threads\": %s, \"rc\": %s, \"t_start\": %s, \"t_end\": %s, \"host\": \"%s\", \"commit\": \"%s\"}\n" \
            $r $r $events "$got" $threads $rc $t $(date +%s.%N) "$G5_HOST" "$G5_GIT_COMMIT" > $d/run.json
        [ $rc -eq 0 ] && echo "$want" > $d/.done
        exit $rc
    ) &
    pids+=($!); ids+=($r)
done
bad=0
for i in "${!pids[@]}"; do
    wait ${pids[$i]}; rc=$?
    [ $rc -eq 0 ] || { echo "run ${ids[$i]} failed with code $rc"; bad=$((bad + 1)); }
done
exit $bad' g5 "$in" "$out" "$threads" "$events" "$@"
bad=$?
echo "{\"host\": \"$(hostname)\", \"runs\": \"$*\", \"failed\": $bad, \"t_start\": $t0, \"t_end\": $(date +%s.%N)}" > "$out/node_$(hostname).json"
stamp "reference Geant4 done, $bad runs failed"
exit "$bad"
