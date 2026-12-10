#!/usr/bin/env bash
# One node: which tracker and muon hits does the limit of 25.5 ns change? (docs/benchmarks/readout_window.md)
#   hit_record_node.sh <result dir> <hepmc file> [processes] [events per process]
# Stock Geant4 of the image with --hit-record, one thread per process, then the readout window and bench/window/hit_record_check.py.
# Then the same with --late-limit 25.5 on the first 16 processes: no hit of the record may have a step past the limit.
# G5_REC_ARMS chooses the arms: "stock limit" (default), and also rules, visit and hit.
#   rules        stock transport with the record of both rules of --late-finish. G5_REC_TRACE="run:event,track ..." prints the steps of these tracks
#   visit, hit   the limit with this rule, all processes: every track has to stop exactly where the rule says
# The event files stay in /tmp of the node.
set -uo pipefail
res="${1:?result dir}"; in="${2:?hepmc file}"; procs="${3:-128}"; per="${4:-8}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; : "${G5_WINDOW_BIN:?}" "${G5_PLUGIN_PATH:?}"
arms=" ${G5_REC_ARMS:-stock limit} "
export G5_SCRATCH=/tmp/g5rec; mkdir -p "$G5_SCRATCH" "$res"; source "$here/node_setup.sh"
w="$G5_SCRATCH/${SLURM_JOB_ID:-nojob}"; mkdir -p "$w"; cp "$in" "$w/in.hepmc3"; bad=0
run() {  # <arm> <processes> [options]
    local arm="$1" n="$2"; shift 2; stamp "$arm: $n processes, $per events each"
    # One input file per process, as bench.py does: ddsim of the image can't skip events of this file.
    python3 - "$w/in.hepmc3" "$w/in_$arm" "$n" "$per" <<'PY' || { stamp "cannot cut the input"; bad=1; return; }
import os, sys
src, out, n, per = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
os.makedirs(out)
header, files, index = [], [open("%s/%03d.hepmc3" % (out, i), "w") for i in range(n)], -1
for line in open(src):
    if line.startswith("E "):
        index += 1
        if index == 0:
            for f in files:
                f.writelines(header)
    if line.startswith("HepMC::Asciiv3-END") or index >= n * per:
        break
    if index < 0:
        header.append(line)
    else:
        files[index // per].write(line)
for f in files:
    f.write("HepMC::Asciiv3-END_EVENT_LISTING\n")
    f.close()
sys.exit(index + 1 < n * per)
PY
    inimage bash -c 'repo=$0; w=$1; arm=$2; n=$3; per=$4; win=$5; trace=$6; shift 6
        one() { d=$w/$arm/$(printf %03d $1); mkdir -p $d; shift
            t=; for x in $trace; do [ "$arm/${x%%:*}" = "rules/$(basename $d)" ] && t="--hit-record-trace ${x#*:}"; done
            python3 $repo/stack/ddsim_golden.py --input $w/in_$arm/$(basename $d).hepmc3 --events $per --threads 1 --seed $((1001 + 10#$(basename $d))) \
                --output $d/edm4hep.root --hit-record $d/record $t "$@" > $d/log.txt 2>&1 && $win $d/edm4hep.root $d/windowed.root --window 25 > $d/window.txt 2>&1 || echo "failed: $d"; }
        for i in $(seq 0 $((n - 1))); do one $i "$@" & done; wait' "$G5_REPO_DIR" "$w" "$arm" "$n" "$per" "$G5_WINDOW_BIN" "${G5_REC_TRACE:-}" "$@"
    grep -H "^G5_TRACE\|^G5_RETURNED" "$w/$arm"/*/log.txt | sed "s#$w/##" | gzip -9n > "$res/steps_$arm.txt.gz"
    grep -H "^G5_HIT_RECORD\|^G5_WINDOW\|^G5_DDSIM_DONE" "$w/$arm"/*/log.txt | sed "s#$w/##" > "$res/counts_$arm.txt"
    [ "$(grep -c "G5_DDSIM_DONE rc=0 .* events=$per " "$res/counts_$arm.txt")" = "$n" ] || { stamp "Geant4 failed: $arm"; for d in "$w/$arm"/*; do grep -q "G5_DDSIM_DONE rc=0" "$d/log.txt" || { tail -n 30 "$d/log.txt" > "$res/failed_${arm}_$(basename "$d").txt"; break; }; done; bad=1; }
}
# First two events: does the record reproduce the file? Nothing else is read from them.
full="$per"; per=1; run dry 2; per="$full"
inimage python3 "$G5_REPO_DIR/bench/window/hit_record_check.py" "$w"/dry/* --events 1 > "$res/dry.txt" 2>&1; rc=$?
stamp "dry run: rc=$rc"; [ "$bad" = 0 ] && [ $rc != 2 ] && grep -q "has the bits of the file" "$res/dry.txt" || { stamp "stopped after the dry run"; exit 2; }
check() {  # <arm> <output name> [options]
    local arm="$1" out="$2"; shift 2
    inimage python3 "$G5_REPO_DIR/bench/window/hit_record_check.py" "$w/$arm"/* --events "$per" --json "$res/hits_$out.json" "$@" > "$res/hits_$out.txt" 2>&1; rc=$?
    stamp "$out: rc=$rc $(tail -n 1 "$res/hits_$out.txt")"; [ $rc = 0 ] || bad=1
}
has() { [[ "$arms" == *" $1 "* ]]; }
if has stock; then run stock "$procs"; check stock stock; fi
if has rules; then run rules "$procs" --hit-record-rules; check rules stock; check rules stock_visit --record record_visit; check rules stock_hit --record record_hit; fi
if has limit; then run limit "$((procs < 16 ? procs : 16))" --late-limit 25.5; check limit limit --limit-on; fi
for rule in visit hit; do
    has $rule || continue
    run $rule "$procs" --late-limit 25.5 --late-finish $rule; check $rule $rule --limit-on
    python3 "$G5_REPO_DIR/bench/window/finish_counts.py" "$res/counts_$rule.txt" "$procs" $rule > "$res/stops_$rule.txt" 2>&1; rc=$?; stamp "stops $rule: rc=$rc $(tail -n 1 "$res/stops_$rule.txt")"; [ $rc = 0 ] || bad=1
done
stamp "node done"; exit $bad
