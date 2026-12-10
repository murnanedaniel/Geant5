#!/usr/bin/env bash
# One node: is the output of two runs of the same build bit-identical on many events that were not used before?
#   large_identity_node.sh <result dir> <hepmc file> ...
# For every file, L_EVENTS events (default 1,024) at 16 processes x 16 threads, on the DD4hep with a seed per event:
#   L_REF   options of the reference (words), or fp:<dir> for the fingerprints that an earlier job wrote
#   L_CAND  options of the candidate
#   L_MARK  a pattern (grep) that every worker of the candidate prints and no worker of the reference prints: the option that
#           is tested was on and off as asked. Include a count above zero, for example 'G5_SLAB_WALK gamma .*planes_crossed=[1-9]'
#   L_TESTED  the only option that may differ (bench/gate/same_options.py). If another one differs, nothing is compared
# Only the fingerprints (bench/gate/bitwise.py) are kept; event files stay in /tmp and go away with the next pool.
# G5_PROD_TAR, G5_PROD_MT_TAR: the profile-guided build, and its DD4hep with the seeding patch.
res="${1:?result dir}"; shift; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; mkdir -p "$res"
source "$here/bench/jobs/node_setup.sh"
: "${G5_PLUGIN_PATH:?}" "${L_REF?}" "${L_CAND:?}" "${L_MARK:?}" "${L_TESTED:?}"
scr="$(mktemp -d "$G5_SCRATCH/large.XXXXXX")"; mkdir -p /tmp/g5install
procs="${L_PROCS:-16}" thr="${L_THREADS:-16}" n="${L_EVENTS:-1024}"
[ $((n % procs)) = 0 ] || { echo "L_EVENTS is not a multiple of L_PROCS"; exit 2; }
b=bo-pgo-tls-name; tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
[ -d /tmp/g5install/$b-g4 ] || { tar -xf "${G5_PROD_TAR:?}" -C /tmp/g5install && tar -xf "${G5_PROD_MT_TAR:?}" -C /tmp/g5install; } || exit 1
export G5_G4_PREFIX=/tmp/g5install/$b-g4 G5_DD4HEP_PREFIX=/tmp/g5install/$b-dd4hepmt
preload="$(ls $G5_G4_PREFIX/lib/libG4*.so | paste -sd:):$tbb"   # only for the simulation
{ git -C "$here" rev-parse HEAD; git -C "$here" status --short; sha256sum "$G5_PLUGIN_PATH"/*.so "$G5_PROD_TAR" "$G5_PROD_MT_TAR"; echo "ref: $L_REF"; echo "cand: $L_CAND"; } > "$res/code_$(hostname).txt"
# One option string has to be the start of the other, and both sides have to use the same builds.
words() { echo $*; }
refuse() { stamp "REFUSED: $*"; exit 1; }
ref_opts="$(words $L_REF)"
if [[ "$L_REF" = fp:* ]]; then
    d="${L_REF#fp:}"; ref_opts="$(words $(sed -n 's/^cand: //p' "$d"/code_*.txt | sort -u))"
    [ "$(grep -h "\.tar$" "$d"/code_*.txt | sort -u)" = "$(grep -h "\.tar$" "$res/code_$(hostname).txt" | sort -u)" ] || refuse "another build in $d"
fi
cand_opts="$(words $L_CAND)"
[[ "$cand_opts" = "$ref_opts"* || "$ref_opts" = "$cand_opts"* ]] || refuse "options '$ref_opts' and '$cand_opts'"

pool() { # pool <ref|cand> <file tag> <input> <seed> <options>
    local t="$2_$1" kind="$1" in="$3" seed="$4"; shift 4; stamp "pool $t: $procs x $thr, $n events, options: $*"
    G5_PRELOAD="$preload" bench throughput --input "$in" --result "$scr/pool_$t.json" --out-dir "$scr/$t" --procs "$procs" --threads "$thr" \
        --events-per-proc $((n / procs)) --seed "$seed" --keep-output "$@" > "$scr/pool_$t.log" 2>&1
    grep -h "G5_WINDOW\|G5_NULLFIELD\|G5_SLAB_WALK [gn].*tracks\|G5_ELECTRON_MANAGER\|G5_DDSIM_DONE" "$scr/$t"/w*/log.txt > "$res/logs_$t.txt"
    [ "$(grep -c "G5_DDSIM_DONE rc=0" "$res/logs_$t.txt")" = "$procs" ] || { stamp "pool $t: a worker failed"; tail -qn 3 "$scr/$t"/w*/log.txt | head -40; exit 1; }
    local on; on="$(grep -l -- "$L_MARK" "$scr/$t"/w*/log.txt | wc -l)"
    [ "$on" = "$([ "$kind" = cand ] && echo "$procs" || echo 0)" ] || { stamp "pool $t: the tested option was on in $on workers"; exit 1; }
    inimage bash -c 'set -o pipefail; ls "$0"/*/edm4hep.root | xargs -P 16 -I{} sh -c "python3 $1/bitwise.py fingerprint {} -o {}.fp.json > /dev/null" \
        && python3 $1/bitwise.py merge "$0"/*/edm4hep.root.fp.json -o "$2"' "$scr/$t" "$here/bench/gate" "$scr/fp_$t.json" \
        && [ -s "$scr/fp_$t.json" ] || { stamp "pool $t: no fingerprint"; exit 1; }
    gzip -c "$scr/fp_$t.json" > "$res/fp_$t.json.gz"
    rm -f "$scr/$t"/*/edm4hep.root
}
bad=0
for f in "$@"; do
    k="$(basename "$f")"; k="${k%%.*}"; ln -sf "$f" "$scr/$k.hepmc3"; seed=$((k * 100 + 1))
    case "$L_REF" in
    fp:*) gunzip -c "${L_REF#fp:}/fp_${k}_cand.json.gz" > "$scr/fp_${k}_ref.json" || exit 1; ref_logs="${L_REF#fp:}/logs_${k}_cand.txt" ;;
    *) pool ref "$k" "$scr/$k.hepmc3" "$seed" $L_REF; ref_logs="$res/logs_${k}_ref.txt" ;;
    esac
    pool cand "$k" "$scr/$k.hepmc3" "$seed" $L_CAND
    python3 "$here/bench/gate/same_options.py" "$ref_logs" "$res/logs_${k}_cand.txt" --tested "$L_TESTED" > "$res/options_$k.txt" 2>&1 \
        || { tail -1 "$res/options_$k.txt"; stamp "$k: NOT COMPARED"; bad=1; continue; }
    inimage python3 "$here/bench/gate/bitwise.py" compare "$scr/fp_${k}_ref.json" "$scr/fp_${k}_cand.json" --json "$res/bitwise_$k.json" > "$res/bitwise_$k.txt" 2>&1 || bad=1
    python3 -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["events_compared"] != int(sys.argv[2]))' "$res/bitwise_$k.json" "$n" || { stamp "$k: not all events compared"; bad=1; }
    stamp "$k: $(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print("events", d["events_compared"], "differing", d["events_differing"], "only in one run", d["events_only_in_reference"]+d["events_only_in_candidate"])' "$res/bitwise_$k.json") $(tail -1 "$res/bitwise_$k.txt")"
done
stamp "node done, $([ $bad = 0 ] && echo "all identical" || echo "NOT IDENTICAL OR INCOMPLETE")"; exit $bad
