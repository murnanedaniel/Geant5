#!/usr/bin/env bash
# One node: does --late-finish give the same events with and without the exact options (slab walk, lean e-/e+ step, zero-field driver)?
# These options replace step loops, so the per-step bookkeeping of the rule may be left out there.
#   finish_combination_node.sh <result dir> <HepMC file> <events> <seed>
# Four pools at 16 x 16 on the build with one seed per event (T_MT_TAR), all with the 25.5 ns limit and the 25 ns window:
#   limit_stock   no exact options             limit_exact   with the options in T_BASE
#   rule_stock    --late-finish T_FINISH       rule_exact    --late-finish T_FINISH and the options in T_BASE
# The test is rule_stock against rule_exact, with equal counts of finished tracks and steps. limit_stock against limit_exact is the
# control: a difference there is not from the rule. limit_exact against rule_exact shows whether the rule changes any event at all.
res="${1:?result dir}" in="${2:?HepMC file}" events="${3:?events}" seed="${4:?seed}"; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; mkdir -p "$res" "${G5_SCRATCH:?}"
source "$here/bench/jobs/node_setup.sh"
: "${G5_PLUGIN_PATH:?}" "${T_MT_TAR:?}" "${T_BASE:?}" "${T_FINISH:?visit or hit}"
scr="$(mktemp -d "$G5_SCRATCH/fincomb.XXXXXX")"; trap 'rm -rf "$scr"' EXIT; mkdir -p /tmp/g5install
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
stop() { stamp "STOPPED: $*"; exit 1; }
[ $((events % 16)) = 0 ] || stop "events not a multiple of 16"
for d in $(tar -tf "${T_TAR:?}" | cut -d/ -f1 | sort -u); do [ -d "/tmp/g5install/$d" ] || tar -xf "$T_TAR" -C /tmp/g5install "$d" || exit 1; done
for d in $(tar -tf "$T_MT_TAR" | cut -d/ -f1 | sort -u); do [ -d "/tmp/g5install/$d" ] || tar -xf "$T_MT_TAR" -C /tmp/g5install "$d" || exit 1; done
b="$(tar -tf "$T_TAR" | cut -d/ -f1 | sort -u | sed -n 's/-g4$//p')"
export G5_G4_PREFIX="/tmp/g5install/$b-g4" G5_DD4HEP_PREFIX="/tmp/g5install/$b-dd4hepmt"
[ -d "$G5_DD4HEP_PREFIX" ] || stop "no $G5_DD4HEP_PREFIX"
preload="$(ls "$G5_G4_PREFIX"/lib/libG4*.so | paste -sd:):$tbb"
{ git -C "$here" rev-parse HEAD; git -C "$here" status --short; sha256sum "$G5_PLUGIN_PATH"/*.so "$T_TAR" "$T_MT_TAR" "$in"; echo "exact options: $T_BASE"; echo "rule: $T_FINISH, events $events, seed $seed"; } > "$res/code_$(hostname).txt"
ln -sf "$in" "$scr/input.hepmc3"
for t in limit_stock limit_exact rule_stock rule_exact; do
    opts=(--late-limit 25.5 --readout-window 25); base=()
    [[ $t = *_exact ]] && read -r -a base <<< "$T_BASE"
    [[ $t = rule_* ]] && opts+=(--steering-arg=--late-finish "--steering-arg=$T_FINISH")
    stamp "pool $t: ${base[*]} ${opts[*]}"
    G5_PRELOAD="$preload" bench throughput --input "$scr/input.hepmc3" --result "$res/pool_$t.json" --out-dir "$scr/$t" --procs 16 --threads 16 --pin compact \
        --events-per-proc $((events / 16)) --seed "$seed" --keep-output ${base[@]+"${base[@]}"} "${opts[@]}" --label "finish rule $t" > "$res/pool_$t.log" 2>&1
    (cd "$scr/$t" && grep -HE "G5_(WINDOW|READOUT|SLAB_WALK [gn].*tracks|ELECTRON_MANAGER|ZERO_FIELD|LIBS|DDSIM_DONE)" w*/log.txt) | cut -c1-300 > "$res/logs_$t.txt"
    python3 -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["pool"]["all_ok"] is not True)' "$res/pool_$t.json" \
        || { tail -qn 3 "$scr/$t"/w*/log.txt | head -40; stop "pool $t failed"; }
    [ "$(grep -c "G5_LIBS geant4=$G5_G4_PREFIX/lib dd4hep=$G5_DD4HEP_PREFIX/lib" "$res/logs_$t.txt")" = 16 ] || stop "pool $t: not the libraries of $b"
    [ "$(grep -c "G5_WINDOW_FINISH rule=" "$res/logs_$t.txt")" = "$([[ $t = rule_* ]] && echo 16 || echo 0)" ] || stop "pool $t: wrong number of workers with the rule"
    inimage bash -c 'set -o pipefail; ls "$0"/*/edm4hep.root | xargs -P 16 -I{} sh -c "python3 $1/bitwise.py fingerprint {} -o {}.fp.json > /dev/null" \
        && python3 $1/bitwise.py merge "$0"/*/edm4hep.root.fp.json -o "$2"' "$scr/$t" "$here/bench/gate" "$scr/fp_$t.json" && [ -s "$scr/fp_$t.json" ] || stop "pool $t: no fingerprint"
    rm -rf "${scr:?}/$t"
done
for p in "limit_stock limit_exact" "rule_stock rule_exact" "limit_exact rule_exact"; do
    read -r x y <<< "$p"
    inimage python3 "$here/bench/gate/bitwise.py" compare "$scr/fp_$x.json" "$scr/fp_$y.json" --json "$res/bitwise_${x}_$y.json" > "$res/bitwise_${x}_$y.txt" 2>&1
    stamp "$x and $y: $(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print("events", d["events_compared"], "differing", d["events_differing"], "collections", d["collections_compared"])' "$res/bitwise_${x}_$y.json")"
done
for t in rule_stock rule_exact; do
    stamp "$t: $(awk -F'tracks=| steps=' '/G5_WINDOW_FINISH/ {t += $2; s += $3} END {print t " tracks finished, " s " steps"}' "$res/logs_$t.txt")"
done
python3 - "$res" "$events" <<'PY'
import json, re, sys
res, n = sys.argv[1], int(sys.argv[2])
d = json.load(open(res + "/bitwise_rule_stock_rule_exact.json"))
def counts(t): return [tuple(map(sum, zip(*[map(int, m) for m in re.findall(r"G5_WINDOW_FINISH rule=\d+ tracks=(\d+) steps=(\d+)", open("%s/logs_%s.txt" % (res, t)).read())])))]
a, b = counts("rule_stock"), counts("rule_exact")
ok = d["events_compared"] == n and d["identical"] is True and a == b and a[0][0] > 0
print("COMBINATION " + ("PASSES" if ok else "FAILS"), "counts", a, b); sys.exit(not ok)
PY
