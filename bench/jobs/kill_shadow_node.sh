#!/usr/bin/env bash
# One node: the shadow run of a frozen decision at birth (docs/benchmarks/invisible_subtrees.md), with the official build and options.
#   kill_shadow_node.sh <result dir> <kill_table.txt>
# For each input of S_INPUTS (file:seed, S_EVENTS events each): an official pool and a pool with --kill-shadow, which marks what the
# table would remove and must give the same events bit for bit. Then S_PAIRS pairs of timing pools without output on the first input,
# official and --kill-shadow-mark 0 (the decisions only) in turn: their difference is the cost of the decisions with their features. The plugin is kept in <result dir>/plugin.
# Event files stay on the node and are removed after their fingerprint.
set -uo pipefail
res="${1:?result dir}"; table="$(cd "$(dirname "${2:?kill table}")" && pwd)/$(basename "$2")"; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; [ ! -e "$res/code.txt" ] || { echo "$res is used"; exit 2; }
mkdir -p "$res" "${G5_SCRATCH:?}"; res="$(cd "$res" && pwd)"
unset G5_PLUGIN_PATH G5_PRELOAD G5_STEERING_ARGS; export G5_REPO_DIR="$here"; source "$here/bench/jobs/node_setup.sh"; [ -z "${S_G4DATA:-}" ] || export G5_G4DATA="$S_G4DATA"
I="${S_INSTALL:-/tmp/g5install}"; mkdir -p "$I"; scr="$(mktemp -d "$G5_SCRATCH/shadow.XXXXXX")"; trap 'rm -rf "${scr:?}"' EXIT
procs="${S_PROCS:-16}" thr="${S_THREADS:-16}"; stop() { stamp "STOPPED: $*"; exit 1; }
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
official=(--slab-walk both --steering-arg=--electron-manager --steering-arg=lean --steering-arg=--zero-field --steering-arg=on
          --late-limit 25.5 --readout-window 25 --steering-arg=--late-finish --steering-arg=hit
          --steering-arg=--constant-field --steering-arg=on --steering-arg=--ui "--steering-arg=/run/eventModulo~1"
          --steering-arg=--em-settings --steering-arg=deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3)
{ git -C "$here" rev-parse HEAD; git -C "$here" status --short; hostname; } > "$res/code.txt"

name() { tar -tf "$1" | cut -d/ -f1 | sort -u | sed -n 's/-g4$//p'; }
pool() { # pool <tag> <events per process> <options>
    local t="$1" n="$2" pre; shift 2
    pre="$(ls "$I/$b-g4"/lib/libG4*.so | paste -sd:):$tbb"; stamp "pool $t: $procs x $thr, $n events per process, $*"
    ( export G5_G4_PREFIX="$I/$b-g4" G5_DD4HEP_PREFIX="$I/$b-dd4hepmt" G5_PLUGIN_PATH="$res/plugin" G5_PRELOAD="$pre"
      inimage python3 "$here/bench/bench.py" throughput --result "$res/pool_$t.json" --out-dir "$scr/$t" --procs "$procs" --threads "$thr" \
          --events-per-proc "$n" --pin compact "$@" --label "kill shadow $t" ) > "$res/pool_$t.log" 2>&1
    (cd "$scr/$t" && grep -HE "G5_(WINDOW|READOUT|SLAB_WALK [gn].*tracks|ELECTRON_MANAGER|ZERO_FIELD|CONSTANT_FIELD|LIBS|DDSIM_DONE|EM_DROP)" w*/log.txt) | cut -c1-400 > "$res/logs_$t.txt"
    (cd "$scr/$t" && grep -H "G5_SLAB_JUMP" w*/log.txt) >> "$res/logs_$t.txt"
    python3 -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["pool"]["all_ok"] is not True)' "$res/pool_$t.json" || { tail -qn 3 "$scr/$t"/w*/log.txt | head -20; tail -n 300 "$scr/$t"/w000/log.txt > "$res/fail_$t.log"; stop "pool $t failed"; }
    [ "$(grep -c "G5_LIBS geant4=$I/$b-g4/lib dd4hep=$I/$b-dd4hepmt/lib" "$res/logs_$t.txt")" = "$procs" ] || stop "pool $t: other libraries"
    [ "$(grep -c "G5_DDSIM_DONE" "$res/logs_$t.txt")" = "$procs" ] || stop "pool $t: a worker did not finish"
    stamp "$t $(python3 -c 'import json,sys
p=json.load(open(sys.argv[1]))["pool"]
print("node_ms=%.2f loop=%.2f cpu_s=%.3f events=%s" % (3.6e6/p["events_per_node_hour_outer"], p["node_ms_per_event_steady"], p["cpu_s_per_event_loop"], p.get("events")))' "$res/pool_$t.json")"
}
fingerprint() {
    inimage bash -c 'set -o pipefail; ls "$0"/*/edm4hep.root | xargs -P 16 -I{} sh -c "python3 $1/bitwise.py fingerprint {} -o {}.fp.json > /dev/null" \
        && python3 $1/bitwise.py merge "$0"/*/edm4hep.root.fp.json -o "$2"' "$scr/$1" "$here/bench/gate" "$scr/fp_$1.json" && [ -s "$scr/fp_$1.json" ] || stop "no fingerprint of $1"
    gzip -c "$scr/fp_$1.json" > "$res/fp_$1.json.gz"; rm -f "${scr:?}/$1"/w*/edm4hep.root
}
same() { # same <tag> <tag> <events>
    inimage python3 "$here/bench/gate/bitwise.py" compare "$scr/fp_$1.json" "$scr/fp_$2.json" --json "$res/bitwise_$1_$2.json" > "$res/bitwise_$1_$2.txt" 2>&1
    stamp "$1 against $2: $(tail -1 "$res/bitwise_$1_$2.txt")"
    python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); sys.exit(not (d["identical"] is True and d["events_compared"] == int(sys.argv[2]) and d["duplicate_entries"] == [0, 0] and not d["events_differing"] and not d["events_only_in_reference"] and not d["events_only_in_candidate"]))' \
        "$res/bitwise_$1_$2.json" "$3" || { stamp "$1 and $2 are NOT identical"; bad=1; }
}

b="$(name "${S_TAR:?}")"; sha256sum "$S_TAR" "${S_MT_TAR:?}" "${S_PROFILE:?}" "$table" > "$res/inputs.sha256"; bad=0
cp "$table" "$res/kill_table.txt"
procs_events="${S_EVENTS:-512}"; n=$((procs_events / procs))
B="${S_BUILD:-/tmp/g5build}"; [ ! -e "$B/bo-pgo2-plugin" ] || stop "$B/bo-pgo2-plugin is left from an earlier run"
mkdir -p "$B" && tar -xf "$S_PROFILE" -C "$B" --wildcards 'bo-pgo2-plugin/*' || stop "profile"
( export G5_CXX_FLAGS="-march=x86-64 -mtune=generic -fno-semantic-interposition -fvisibility-inlines-hidden -fno-plt -fprofile-use -fprofile-correction -Wmissing-profile -Wno-error=coverage-mismatch" \
      G5_LD_FLAGS="-Wl,-Bsymbolic-functions" G5_CMAKE_EXTRA="-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON" G5_PLUGIN_BUILD_DIR="$B/bo-pgo2-plugin"
  inimage "$here/bench/plugin/build.sh" "$res/plugin" ) > "$res/build_plugin.log" 2>&1 || stop "plugin"
stamp "plugin built, mismatch warnings: $(grep -c "coverage-mismatch\]" "$res/build_plugin.log")"
tar -xf "$S_TAR" -C "$I" && tar -xf "$S_MT_TAR" -C "$I" || stop "unpacking"
specs=()
for spec in ${S_INPUTS:?file:seed list}; do
    f="${spec%%:*}"; seed="${spec##*:}"; tag="r$(basename "$(dirname "$f")")"; sha256sum "$f" >> "$res/inputs.sha256"
    common=(--input "$f" --seed "$seed" --keep-output)
    pool "official_$tag" "$n" "${common[@]}" "${official[@]}"; fingerprint "official_$tag"
    pool "shadow_$tag" "$n" "${common[@]}" "${official[@]}" "--steering-arg=--kill-shadow" "--steering-arg=$table" "--steering-arg=--kill-shadow-out" "--steering-arg=$scr/out_$tag"
    fingerprint "shadow_$tag"; same "official_$tag" "shadow_$tag" "$procs_events"
    [ "$(cat "$scr/out_$tag"/shadow_*.jsonl | wc -l)" = "$procs_events" ] || stop "shadow $tag: $(cat "$scr/out_$tag"/shadow_*.jsonl | wc -l) events marked, $procs_events expected"
    grep -h "G5_KILL_SHADOW" "$scr/shadow_$tag"/w*/log.txt | sort | uniq -c > "$res/table_$tag.txt"
    specs+=("$tag=$scr/out_$tag")
done
py="${S_PYTHON:-/global/common/software/nersc/pe/conda-envs/26.11.0/python-3.13/nersc-python/bin/python}"
"$py" "$here/bench/gate/shadow_loss.py" "${specs[@]}" --json "$res/shadow_loss.json" > "$res/shadow_loss.txt" 2>&1 || stop "loss: $(tail -1 "$res/shadow_loss.txt")"
cat "$res/shadow_loss.txt"
first="${S_INPUTS%% *}"; f="${first%%:*}"; seed="${first##*:}"
# Check of the marking against a real kill, on S_CHECK_EVENTS events of the first input: the rank R is the smallest at which the
# diagnostic of that input loses at least S_CHECK_LOSS of the energy of a calorimeter, so that the loss stands above the noise.
R="$("$py" - "$res/shadow_loss.json" "${specs[0]%%=*}" "${S_CHECK_LOSS:-0.03}" <<'EOF'
import json, sys
d = json.load(open(sys.argv[1]))[sys.argv[2]]["diagnostic_by_rank"]
print(next((x["rank"] for x in d if max(x["energy"]) >= float(sys.argv[3])), d[-1]["rank"]))
EOF
)" || stop "no rank for the check"
stamp "check of the marking at rank $R"
nk=$((${S_CHECK_EVENTS:-64} / procs)); [ "$nk" -ge 1 ] || nk=1
check=(--input "$f" --seed "$seed" --keep-output)
shadowopt=("--steering-arg=--kill-shadow" "--steering-arg=$table")
pool check_official "$nk" "${check[@]}" "${official[@]}"
pool check_shadow "$nk" "${check[@]}" "${official[@]}" "${shadowopt[@]}" "--steering-arg=--kill-shadow-out" "--steering-arg=$scr/check_marks"
pool check_kill "$nk" "${check[@]}" "${official[@]}" "${shadowopt[@]}" "--steering-arg=--kill-shadow-out" "--steering-arg=$scr/check_kill_out" \
    "--steering-arg=--kill-shadow-mark" "--steering-arg=0" "--steering-arg=--kill-shadow-kill-rank" "--steering-arg=$R"
for t in check_official check_kill; do inimage python3 "$here/bench/gate/kill_check.py" extract "$scr/$t" "$res/$t.json" > "$res/extract_$t.txt" 2>&1 || stop "extract $t: $(tail -1 "$res/extract_$t.txt")"; done
rm -f "${scr:?}"/check_*/w*/edm4hep.root
"$py" "$here/bench/gate/kill_check.py" compare "$res/check_official.json" "$res/check_kill.json" "$scr/check_marks" "$R" --json "$res/kill_check.json" > "$res/kill_check.txt" 2>&1; kc=$?
cat "$res/kill_check.txt"; [ $kc = 0 ] || { stamp "the marking does NOT agree with the real kill"; bad=1; }
pairs="${S_PAIRS:-3}"; timing=(--input "$f" --seed "$seed")
for p in $(seq 1 "$pairs"); do
    pool "official_t$p" "$n" "${timing[@]}" "${official[@]}"
    pool "decide_t$p" "$n" "${timing[@]}" "${official[@]}" "--steering-arg=--kill-shadow" "--steering-arg=$table" "--steering-arg=--kill-shadow-out" "--steering-arg=$scr/t_$p" "--steering-arg=--kill-shadow-mark" "--steering-arg=0"
done
python3 - "$res" "$pairs" <<'EOF' | tee "$res/timing.txt"
import json, sys, statistics as st
res, k = sys.argv[1], int(sys.argv[2])
get = lambda t: json.load(open(f"{res}/pool_{t}.json"))["pool"]
for key, name in (("node_ms_per_event_steady", "loop node-ms"), ("cpu_s_per_event_loop", "loop cpu s per event")):
    a = [get(f"official_t{p}")[key] for p in range(1, k + 1)]; b = [get(f"decide_t{p}")[key] for p in range(1, k + 1)]
    d = [y / x - 1 for x, y in zip(a, b)]
    print(f"{name}: official {' '.join(f'{x:.3f}' for x in a)}; decisions {' '.join(f'{x:.3f}' for x in b)}; "
          f"paired change {' '.join(f'{x:+.2%}' for x in d)}, mean {st.mean(d):+.2%}" + (f" sd {st.stdev(d):.2%}" if k > 1 else ""))
EOF
stamp "done, $([ $bad = 0 ] && echo "nothing differs" || echo "NOT IDENTICAL")"; exit $bad
