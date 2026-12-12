#!/usr/bin/env bash
# One node: is the output of two runs of the same build bit-identical on many events that were not used before?
#   large_identity_node.sh <result dir> <hepmc file> ...
# For every file, L_EVENTS events (default 1,024) at 16 processes x 16 threads, on the DD4hep with a seed per event:
#   L_REF   options of the reference (words), or the fingerprints that an earlier job wrote: fp:<dir> for its candidate, fpref:<dir>
#           for its reference
#   L_CAND  options of the candidate
#   L_MARK  a pattern (grep) that every worker of the candidate prints and no worker of the reference prints: the option that
#           is tested was on and off as asked. Include a count above zero, for example 'G5_SLAB_WALK gamma .*planes_crossed=[1-9]'
#   L_TESTED  the only option that may differ (bench/gate/same_options.py). If another one differs, nothing is compared
# Only the fingerprints (bench/gate/bitwise.py) are kept; event files stay in /tmp and go away with the next pool.
# L_KEEP=<dir>: the event files of the candidate are copied there.
# G5_PROD_TAR, G5_PROD_MT_TAR: a build with Geant4 (<name>-g4), and its DD4hep with the seeding patch (<name>-dd4hepmt).
res="${1:?result dir}"; shift; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; mkdir -p "$res"
source "$here/bench/jobs/node_setup.sh"
: "${G5_PLUGIN_PATH:?}" "${L_REF?}" "${L_CAND:?}" "${L_MARK:?}" "${L_TESTED:?}"
scr="$(mktemp -d "$G5_SCRATCH/large.XXXXXX")"; mkdir -p /tmp/g5install
procs="${L_PROCS:-16}" thr="${L_THREADS:-16}" n="${L_EVENTS:-1024}"
[ $((n % procs)) = 0 ] || { echo "L_EVENTS is not a multiple of L_PROCS"; exit 2; }
b="$(tar -tf "${G5_PROD_TAR:?}" | cut -d/ -f1 | sort -u | sed -n 's/-g4$//p')"; [ -n "$b" ] || { echo "no Geant4 in $G5_PROD_TAR"; exit 2; }
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
unpack() { # unpack <tar> <directory it holds>: a directory left by another tar file of the same name is replaced
    local sum; sum="$(sha256sum "$1" | cut -d' ' -f1)"
    [ "$(cat "/tmp/g5install/$2/.tar_sha256" 2>/dev/null)" = "$sum" ] && return 0
    rm -rf "/tmp/g5install/$2" && tar -xf "$1" -C /tmp/g5install && echo "$sum" > "/tmp/g5install/$2/.tar_sha256"
}
unpack "${G5_PROD_TAR:?}" "$b-g4" && unpack "${G5_PROD_MT_TAR:?}" "$b-dd4hepmt" || exit 1
export G5_G4_PREFIX=/tmp/g5install/$b-g4 G5_DD4HEP_PREFIX=/tmp/g5install/$b-dd4hepmt
preload="$(ls $G5_G4_PREFIX/lib/libG4*.so | paste -sd:):$tbb"   # only for the simulation
{ git -C "$here" rev-parse HEAD; git -C "$here" status --short; sha256sum "$G5_PLUGIN_PATH"/*.so "$G5_PROD_TAR" "$G5_PROD_MT_TAR" "$@"; echo "ref: $L_REF"; echo "cand: $L_CAND"; } > "$res/code_$(hostname).txt"
# One option string has to be the start of the other, what is left has to be the tested option alone, and both sides have to use
# the same Geant4 and DD4hep builds and the same inputs. L_OTHER_PLUGIN=1: the plugin of earlier fingerprints may be another one.
[ $# -gt 0 ] || { echo "no input files"; exit 2; }
words() { echo $*; }
refuse() { stamp "REFUSED: $*"; exit 1; }
ref_opts="$(words $L_REF)"
side=""; case "$L_REF" in fp:*) side=cand ;; fpref:*) side=ref ;; esac
if [ -n "$side" ]; then
    d="${L_REF#*:}"; ref_opts="$(words $(sed -n "s/^$side: //p" "$d"/code_*.txt | sort -u))"
    [[ "$ref_opts" != fp* ]] || refuse "$d has no run of its own on that side"
    mine="$res/code_$(hostname).txt"
    [ "$(grep -h "\.tar$" "$d"/code_*.txt | sort -u)" = "$(grep -h "\.tar$" "$mine" | sort -u)" ] || refuse "another build in $d"
    [ -n "${L_OTHER_PLUGIN:-}" ] || [ "$(grep -h "\.so$" "$d"/code_*.txt | cut -d' ' -f1 | sort -u)" = "$(grep -h "\.so$" "$mine" | cut -d' ' -f1 | sort -u)" ] \
        || refuse "another plugin in $d"
    for f in "$@"; do
        sum="$(grep -h " $f$" "$mine" | cut -d' ' -f1)"
        grep -qh "^$sum " "$d"/code_*.txt || refuse "no record in $d that $f was its input"
    done
fi
cand_opts="$(words $L_CAND)"
[[ "$cand_opts" = "$ref_opts"* || "$ref_opts" = "$cand_opts"* ]] || refuse "options '$ref_opts' and '$cand_opts'"
if [ ${#cand_opts} -gt ${#ref_opts} ]; then left="${cand_opts#"$ref_opts"}"; else left="${ref_opts#"$cand_opts"}"; fi
case "$L_TESTED" in
electron_manager) only='^--steering-arg=--electron-manager --steering-arg=lean$' ;;
electron_direct) only='^--steering-arg=--electron-manager --steering-arg=direct$' ;;
zero_field) only='^--steering-arg=--zero-field --steering-arg=on$' ;;
constant_field) only='^--steering-arg=--constant-field --steering-arg=on$' ;;
time_limit) only='^--late-limit [0-9.]+$' ;; slab_walk) only='^--slab-walk [a-z]+$' ;; null_field) only='^--null-field [A-Za-z,]+$' ;;
*) refuse "unknown tested option $L_TESTED" ;;
esac
[[ "$(words $left)" =~ $only ]] || refuse "'$left' is not $L_TESTED alone"

pool() { # pool <ref|cand> <file tag> <input> <seed> <options>
    local t="$2_$1" kind="$1" in="$3" seed="$4"; shift 4; stamp "pool $t: $procs x $thr, $n events, options: $*"
    G5_PRELOAD="$preload" bench throughput --input "$in" --result "$scr/pool_$t.json" --out-dir "$scr/$t" --procs "$procs" --threads "$thr" \
        --events-per-proc $((n / procs)) --seed "$seed" --keep-output "$@" > "$scr/pool_$t.log" 2>&1
    (cd "$scr/$t" && grep -H "G5_WINDOW\|G5_NULLFIELD\|G5_SLAB_WALK [gn].*tracks\|G5_ELECTRON_MANAGER\|G5_ZERO_FIELD\|G5_CONSTANT_FIELD mode\|G5_READOUT\|G5_LIBS\|G5_DDSIM_DONE" w*/log.txt) > "$res/logs_$t.txt"
    [ "$(grep -c "G5_DDSIM_DONE rc=0" "$res/logs_$t.txt")" = "$procs" ] || { stamp "pool $t: a worker failed"; tail -qn 3 "$scr/$t"/w*/log.txt | head -40; exit 1; }
    [ "$(grep -c "G5_LIBS geant4=$G5_G4_PREFIX/lib dd4hep=$G5_DD4HEP_PREFIX/lib" "$res/logs_$t.txt")" = "$procs" ] || { stamp "pool $t: not the libraries of $b"; exit 1; }
    # With the readout window every worker has to report that window and all its events: equal logs on both sides are not enough.
    local win; win="$(echo " $* " | sed -n 's/.* --readout-window \([0-9.]*\) .*/\1/p')"
    if [ -n "$win" ]; then
        [ "$(grep -c "G5_READOUT window_ns=$win events=$((n / procs)) " "$res/logs_$t.txt")" = "$procs" ] || { stamp "pool $t: not every worker applied the $win ns window to its $((n / procs)) events"; exit 1; }
    fi
    local on; on="$(grep -l -- "$L_MARK" "$scr/$t"/w*/log.txt | wc -l)"
    [ "$on" = "$([ "$kind" = cand ] && echo "$procs" || echo 0)" ] || { stamp "pool $t: the tested option was on in $on workers"; exit 1; }
    inimage bash -c 'set -o pipefail; ls "$0"/*/edm4hep.root | xargs -P 16 -I{} sh -c "python3 $1/bitwise.py fingerprint {} -o {}.fp.json > /dev/null" \
        && python3 $1/bitwise.py merge "$0"/*/edm4hep.root.fp.json -o "$2"' "$scr/$t" "$here/bench/gate" "$scr/fp_$t.json" \
        && [ -s "$scr/fp_$t.json" ] || { stamp "pool $t: no fingerprint"; exit 1; }
    gzip -c "$scr/fp_$t.json" > "$res/fp_$t.json.gz"
    if [ -n "${L_KEEP:-}" ] && [ "$kind" = cand ]; then
        for w in "$scr/$t"/w*; do mkdir -p "$L_KEEP/$t/${w##*/}" && cp "$w/edm4hep.root" "$w/log.txt" "$L_KEEP/$t/${w##*/}/" || { stamp "pool $t: not kept"; exit 1; }; done
    fi
    rm -f "$scr/$t"/*/edm4hep.root
}
bad=0
for f in "$@"; do
    k="$(basename "$f")"; k="${k%%.*}"; ln -sf "$f" "$scr/$k.hepmc3"; seed=$((k * 100 + 1))
    case "$side" in
    ?*) gunzip -c "$d/fp_${k}_$side.json.gz" > "$scr/fp_${k}_ref.json" || exit 1; ref_logs="$d/logs_${k}_$side.txt" ;;
    *) pool ref "$k" "$scr/$k.hepmc3" "$seed" $L_REF; ref_logs="$res/logs_${k}_ref.txt" ;;
    esac
    pool cand "$k" "$scr/$k.hepmc3" "$seed" $L_CAND
    python3 "$here/bench/gate/same_options.py" "$ref_logs" "$res/logs_${k}_cand.txt" --tested "${L_TESTED/electron_direct/electron_manager}" > "$res/options_$k.txt" 2>&1 \
        || { tail -1 "$res/options_$k.txt"; stamp "$k: NOT COMPARED"; bad=1; continue; }
    inimage python3 "$here/bench/gate/bitwise.py" compare "$scr/fp_${k}_ref.json" "$scr/fp_${k}_cand.json" --json "$res/bitwise_$k.json" > "$res/bitwise_$k.txt" 2>&1 || bad=1
    python3 -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["events_compared"] != int(sys.argv[2]))' "$res/bitwise_$k.json" "$n" || { stamp "$k: not all events compared"; bad=1; }
    stamp "$k: $(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print("events", d["events_compared"], "differing", d["events_differing"], "only in one run", d["events_only_in_reference"]+d["events_only_in_candidate"])' "$res/bitwise_$k.json") $(tail -1 "$res/bitwise_$k.txt")"
done
stamp "node done, $([ $bad = 0 ] && echo "all identical" || echo "NOT IDENTICAL OR INCOMPLETE")"; exit $bad
