#!/usr/bin/env bash
# Geant4 on one node of the physics gate reference (docs/benchmarks/physics_gate.md).
#   reference_g4.sh <input dir> <output dir> <threads per run> <events per run> <run id>...
# One ddsim process per run id, all at once, in one container. Run <id> reads <input dir>/<id>.hepmc from its
# first event and runs with seed <id>. With the DD4hep seeding patch (G5_DD4HEP_PREFIX) the random stream of an
# event depends on the seed and the position of the event in its file only, so any run can be repeated alone.
#
# A run is done only if (1) ddsim ended with code 0, (2) the output file holds the requested number of events,
# counted in the file itself, and (3) its marker names this seed, event count, thread count, commit, the SHA-256
# of the input file, the DD4hep build and the configuration: a hash of the geometry files next to G5_ODD_COMPACT
# and of the settings G5_ODD_COMPACT, G5_G4_PREFIX, G5_PLUGIN_PATH, G5_STEERING_ARGS and G5_PRELOAD.
#
# G5_STEERING_ARGS: extra options of stack/ddsim_golden.py for a test sample, split at spaces (for example
# "--hepem --woodcock ECalBarrelRegion"). Empty for the reference.
#
# By default every run is made again: a fresh production never skips work. With G5_REUSE=1 a run that is done
# is skipped, so the script can be started again after a time limit. The marker does not see everything: a
# geometry file included from a subdirectory is not hashed (issue 40). Use G5_REUSE=1 only
# to resume the same production. The exit code is the number of runs that are not done.
in="${1:?input dir}"; out="${2:?output dir}"; threads="${3:?threads}"; events="${4:?events}"
shift 4
source "$(dirname "${BASH_SOURCE[0]}")/../jobs/node_setup.sh"
mkdir -p "$out"
if [ -n "${G5_DD4HEP_PREFIX:-}" ]; then
    dd="$(cat "$G5_DD4HEP_PREFIX"/lib/libDDCore.so "$G5_DD4HEP_PREFIX"/lib/libDDG4.so | sha256sum | cut -c1-16)" || exit 3
else
    dd=image
fi
stamp "reference Geant4: reuse=${G5_REUSE:-0}, runs $*, $threads threads each, dd4hep $dd (${G5_DD4HEP_PREFIX:-image}), commit $G5_GIT_COMMIT"
# The marker of a run records these options, so the steering arguments must not change them.
for x in ${G5_STEERING_ARGS:-}; do
    case "$x" in --inp*|--o*|--ev*|--th*|--see*|--sk*|--gun*|--com*)
        stamp "G5_STEERING_ARGS must not set $x"; exit 3 ;; esac
done
t0=$(date +%s.%N)
# The container gets a fixed list of variables (stack/run_in_image.sh): check that this one is in it.
seen="$(inimage bash -c 'printf "%s" "${G5_STEERING_ARGS:-}"' | tail -1)"
[ "$seen" = "${G5_STEERING_ARGS:-}" ] || { echo "G5_STEERING_ARGS does not reach the container: '$seen'"; exit 98; }
inimage bash -c '
in=$1; out=$2; threads=$3; events=$4; dd=$5; reuse=$6; shift 6
# A preload (G5_PRELOAD) is for ddsim only: the Geant4 libraries bring in an OpenSSL that breaks sha256sum.
pre="${LD_PRELOAD:-}"; unset LD_PRELOAD
count() {  # events in an output file, counted in the file; -1 if it cannot be read
    python3 -c "
import sys, ROOT
ROOT.gErrorIgnoreLevel = ROOT.kFatal
f = ROOT.TFile.Open(sys.argv[1])
t = f.Get(\"events\") if f and not f.IsZombie() else None
print(\"G5_EVENTS_IN_FILE\", int(t.GetEntries()) if t else -1)" "$1" 2>/dev/null | grep G5_EVENTS_IN_FILE | tail -1 | cut -d" " -f2
}
compact=${G5_ODD_COMPACT:-/opt/odd/xml/OpenDataDetector.xml}
[ -s "$compact" ] || { echo "no geometry file $compact"; exit 99; }
cfg=$( { echo "compact=$compact g4=${G5_G4_PREFIX:-image} plugins=${G5_PLUGIN_PATH:-none}${G5_STEERING_ARGS:+ steering=$G5_STEERING_ARGS}${pre:+ preload=$pre}"
         for x in $(ls "$(dirname "$compact")"/*.xml | sort); do sha256sum < "$x"; done; } | sha256sum | cut -c1-16)
pids=(); ids=()
for r in "$@"; do
    (
        d=$out/run_$r
        sha=$(sha256sum $in/$r.hepmc 2>/dev/null | cut -c1-64)
        [ -n "$sha" ] || { echo "run $r: no input file $in/$r.hepmc"; rm -f $d/.done; exit 91; }
        want="seed=$r events=$events threads=$threads commit=$G5_GIT_COMMIT input_sha256=$sha dd4hep=$dd config=$cfg"
        if [ "$reuse" = 1 ] && [ -f $d/.done ] && [ "$(cat $d/.done)" = "$want" ] && [ "$(count $d/edm4hep.root)" = "$events" ]; then
            echo "run $r: done before, skipped"; exit 0
        fi
        mkdir -p $d
        rm -f $d/.done $d/run.json
        t=$(date +%s.%N)
        ${pre:+env LD_PRELOAD="$pre"} python3 $G5_REPO/stack/ddsim_golden.py --input $in/$r.hepmc --output $d/edm4hep.root \
            --events $events --threads $threads --seed $r ${G5_STEERING_ARGS:-} > $d/ddsim.log 2>&1
        rc=$?
        got=$(count $d/edm4hep.root)
        [ $rc -eq 0 ] && [ "$got" != "$events" ] && rc=90
        printf "{\"run\": %s, \"seed\": %s, \"events\": %s, \"events_in_file\": \"%s\", \"threads\": %s, \"rc\": %s, \"t_start\": %s, \"t_end\": %s, \"host\": \"%s\", \"commit\": \"%s\", \"input_sha256\": \"%s\", \"dd4hep\": \"%s\", \"config\": \"%s\"}\n" \
            $r $r $events "$got" $threads $rc $t $(date +%s.%N) "$G5_HOST" "$G5_GIT_COMMIT" "$sha" "$dd" "$cfg" > $d/run.json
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
exit $bad' g5 "$in" "$out" "$threads" "$events" "$dd" "${G5_REUSE:-0}" "$@"
bad=$?
echo "{\"host\": \"$(hostname)\", \"runs\": \"$*\", \"failed\": $bad, \"t_start\": $t0, \"t_end\": $(date +%s.%N)}" > "$out/node_$(hostname).json"
stamp "reference Geant4 done, $bad runs failed"
exit "$bad"
