#!/usr/bin/env bash
# One node: capture of Bertini calls in the official configuration, replay, and profiles (docs/benchmarks/bertini_capture.md).
#   cascade_capture_node.sh <result dir>
# 1. build      libGeant5Cascade.so and g5_cascade_replay against the image (bench/cascade/build.sh)
# 2. identity   with the proxy in count and record mode the events are bit-identical to those without it: 16 x 1 thread x 1 event
#               (non-seeded DD4hep), then 16 x 16 threads x 16 events on the DD4hep that seeds every event (C_MT_TAR)
# 3. timing     official pools, 16 x 16 x C_EVENTS events with --same-events: plain, count, record, record, count, plain
#               (the class thresholds of the record pools come from the first count pool)
# 4. replay     the lowest 10,000 priorities of the first record pool plus up to 200 calls of each smaller class: original order,
#               a shuffle, and 10 parts of 100 calls each in its own process; then the corpus under perf with call stacks
# 5. profile    one official pool (16 x 16 x C_PERF_EVENTS) under perf with call stacks at a low rate
# T_TAR, T_PLUGIN, C_MT_TAR, G5_INPUT. Symbols are read later against the -g build (bench/jobs/cascade_debug_build.sh).
set -uo pipefail
res="${1:?result dir}"; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; mkdir -p "$res" "${G5_SCRATCH:?}"; res="$(cd "$res" && pwd)"
unset G5_PLUGIN_PATH G5_PRELOAD G5_STEERING_ARGS; export G5_REPO_DIR="$here"; source "$here/bench/jobs/node_setup.sh"
: "${T_TAR:?}" "${T_PLUGIN:?}" "${C_MT_TAR:?}" "${G5_INPUT:?}"
EV="${C_EVENTS:-128}"; PEV="${C_PERF_EVENTS:-64}"; NREC="${C_RECORDS:-15000}"
I=/tmp/g5install; mkdir -p "$I"; scr="$(mktemp -d "$G5_SCRATCH/cascade.XXXXXX")"
stop() { stamp "STOPPED: $*"; exit 1; }
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
opts=(--slab-walk both --steering-arg=--electron-manager --steering-arg=lean --steering-arg=--zero-field --steering-arg=on
      --steering-arg=--constant-field --steering-arg=on --steering-arg=--ui "--steering-arg=/run/eventModulo~1"
      --late-limit 25.5 --readout-window 25 --steering-arg=--late-finish --steering-arg=hit
      --steering-arg=--em-settings --steering-arg=deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3)
for t in "$T_TAR" "$C_MT_TAR"; do for d in $(tar -tf "$t" | cut -d/ -f1 | sort -u); do [ -d "$I/$d" ] || tar -xf "$t" -C "$I" "$d" || stop "unpacking"; done; done
b="$(tar -tf "$T_TAR" | cut -d/ -f1 | sort -u | sed -n 's/-g4$//p')"
G4P="$I/$b-g4"; DDP="$I/$b-dd4hep"; DDMT="$I/$(tar -tf "$C_MT_TAR" | cut -d/ -f1 | sort -u)"
preload="$(ls "$G4P"/lib/libG4*.so | paste -sd:):$tbb"

stamp "build"
C="$res/cascade_lib"; inimage "$here/bench/cascade/build.sh" "$C" "$scr/cbuild" > "$res/build.log" 2>&1 || { tail -20 "$res/build.log"; stop "build"; }
{ git -C "$here" rev-parse HEAD; git -C "$here" status --short; hostname; sha256sum "$T_TAR" "$C_MT_TAR" "$T_PLUGIN/libGeant5Bench.so" "$C"/* "$G5_INPUT"; } > "$res/code.txt"
export G5_G4_PREFIX="$G4P" G5_DD4HEP_PREFIX="$DDP" G5_PLUGIN_PATH="$T_PLUGIN:$C"

# pool <tag> <procs> <threads> <events> <cascade spec or "-"> [bench options]
pool() {
    local t="$1" p="$2" w="$3" n="$4" spec="$5"; shift 5
    local extra=(); [ "$spec" = - ] || extra=(--steering-arg=--cascade "--steering-arg=$scr/cap_$t$spec")
    stamp "pool $t: $p x $w x $n, cascade ${spec}"
    G5_PRELOAD="$preload" bench throughput --input "$G5_INPUT" --same-events --result "$res/pool_$t.json" --out-dir "$scr/$t" --procs "$p" --threads "$w" \
        --events-per-proc "$n" --seed 3001 --pin compact "${opts[@]}" "${extra[@]}" "$@" --label "cascade $t" > "$res/pool_$t.log" 2>&1
    (cd "$scr/$t" && grep -HE "G5_(WINDOW|READOUT|SLAB_WALK [gn].*tracks|ELECTRON_MANAGER|ZERO_FIELD|CONSTANT_FIELD|LIBS|DDSIM_DONE|EM_DROP|EM_SETTINGS stopped|CASCADE)" w*/log.txt) | cut -c1-300 > "$res/logs_$t.txt"
    python3 -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["pool"]["all_ok"] is not True)' "$res/pool_$t.json" || { tail -qn 3 "$scr/$t"/w*/log.txt | head -20; stop "pool $t failed"; }
    [ "$(grep -c "G5_LIBS geant4=$G5_G4_PREFIX/lib dd4hep=$G5_DD4HEP_PREFIX/lib" "$res/logs_$t.txt")" = "$p" ] || stop "pool $t: other libraries"
    [ "$(grep -lE "G5_EM_SETTINGS stopped_when_made=[1-9]" "$scr/$t"/w*/log.txt | wc -l)" = "$p" ] || stop "pool $t: the drop did not act in every process"
    if [ "$spec" != - ]; then
        [ "$(grep -c "G5_CASCADE installed" "$res/logs_$t.txt")" = "$p" ] || stop "pool $t: the capture is not installed in every process"
        grep -q "G5_CASCADE REFUSED" "$res/logs_$t.txt" && stop "pool $t: $(grep -m1 "REFUSED" "$res/logs_$t.txt")"
        mkdir -p "$res/cap_$t"; cp "$scr/cap_$t"/counts_*.txt "$scr/cap_$t"/manifest_*.txt "$res/cap_$t/"
    fi
    [ "$w" = 1 ] || stamp "$t $(python3 -c 'import json,sys; p=json.load(open(sys.argv[1]))["pool"]; print("node_ms=%.2f cpu_s=%.3f" % (3.6e6/p["events_per_node_hour_outer"], p["cpu_s_per_event_loop"]))' "$res/pool_$t.json")"
}
fingerprint() { # fingerprint <tag>: all events of the pool, then its edm4hep files are removed
    local t="${1:?}"
    inimage bash -c 'set -o pipefail; ls "$0"/*/edm4hep.root | xargs -P 32 -I{} sh -c "python3 $1/bitwise.py fingerprint {} -o {}.fp.json > /dev/null" \
        && python3 $1/bitwise.py merge "$0"/*/edm4hep.root.fp.json -o "$2"' "$scr/$t" "$here/bench/gate" "$scr/fp_$t.json" && [ -s "$scr/fp_$t.json" ] || stop "$t: no fingerprint"
    rm -f -- "${scr:?}/${t:?}"/*/edm4hep.root
}
same() { # same <a> <b> <events>
    inimage python3 "$here/bench/gate/bitwise.py" compare "$scr/fp_$1.json" "$scr/fp_$2.json" --json "$res/bitwise_$1_$2.json" > "$res/bitwise_$1_$2.txt" 2>&1 || stop "$2 differs from $1: $(tail -1 "$res/bitwise_$1_$2.txt")"
    python3 -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["events_compared"] != int(sys.argv[2]))' "$res/bitwise_$1_$2.json" "$3" || stop "$1 $2: not all $3 events compared"
    stamp "identity $1 $2: $3 events, $(tail -1 "$res/bitwise_$1_$2.txt")"
}

# ---- 2. identity ----
for m in plain count record; do
    case $m in plain) s=- ;; count) s="" ;; record) s=",record=0.01" ;; esac
    pool id1_$m 16 1 1 "$s" --keep-output; fingerprint id1_$m
done
same id1_plain id1_count 16; same id1_plain id1_record 16
export G5_DD4HEP_PREFIX="$DDMT"
for m in plain count record; do
    case $m in plain) s=- ;; count) s="" ;; record) s=",record=0.001" ;; esac
    pool idmt_$m 16 16 16 "$s" --keep-output; fingerprint idmt_$m
done
same idmt_plain idmt_count 256; same idmt_plain idmt_record 256
export G5_DD4HEP_PREFIX="$DDP"

# ---- 3. timing ----
pool t1_plain 16 16 "$EV" -
pool t2_count 16 16 "$EV" ""
python3 - "$res/cap_t2_count" "$NREC" "$res/classes.txt" <<'P' || stop "class thresholds"
import glob, sys
calls = {}
manifest = open(sorted(glob.glob(sys.argv[1] + "/manifest_*.txt"))[0]).read()
bert = {int(l.split("instance=")[1].split()[0]) for l in manifest.splitlines() if l.startswith("G5_CASCADE_SLOT") and l.endswith("bertini=1")}
for f in glob.glob(sys.argv[1] + "/counts_*.txt"):
    for l in open(f):
        i, p, n, ns = l.split(); i = int(i)
        if i in bert: calls[(i, p)] = calls.get((i, p), 0) + int(n)
total = sum(calls.values()); base = int(sys.argv[2]) / total
with open(sys.argv[3], "w") as o:
    for (i, p), n in sorted(calls.items()):
        t = min(1.0, 300.0 / n)
        if t > base: o.write("%d %s %.6g\n" % (i, p, t))
print("calls", total, "base threshold %.6g" % base)
open(sys.argv[3] + ".base", "w").write("%.6g\n" % base)
P
base="$(cat "$res/classes.txt.base")"
pool t3_record 16 16 "$EV" ",record=$base,classes=$res/classes.txt,contig=3001:2"
mkdir -p "$res/records"; cp "$scr/cap_t3_record"/rec_*.bin "$scr/cap_t3_record"/contig_*.bin "$res/records/"
pool t4_record 16 16 "$EV" ",record=$base,classes=$res/classes.txt"
pool t5_count 16 16 "$EV" ""
pool t6_plain 16 16 "$EV" -

# ---- 4. replay ----
# Without G5_DD4HEP_PREFIX stack/env.sh preloads the Geant4 of G5_G4_PREFIX; the replay is linked against the image's Geant4.
export G5_PRELOAD="$tbb"; unset G5_DD4HEP_PREFIX
man="$(ls "$res/cap_t3_record"/manifest_*.txt | head -1)"
inimage "$C/g5_cascade_replay" select "$res/corpus.bin" 10000 200 "$res/records"/rec_*.bin > "$res/corpus.csv" 2> "$res/select.txt" || stop "select"
stamp "corpus: $(tail -1 "$res/select.txt")"
rp() { # rp <core> <tag> <order>
    taskset -c "$1" "$here/stack/run_in_image.sh" "$C/g5_cascade_replay" run "$man" "$res/corpus.bin" "$3" > "$res/replay_$2.csv" 2> "$res/replay_$2.err"
}
rp 0 original original & rp 1 shuffle shuffle:1 &
for k in 0 1 2 3 4 5 6 7 8 9; do rp $((2 + k)) part$k "part:$((k * 1000)):100" & done
wait
grep -h "SUMMARY\|STOPPED" "$res"/replay_*.csv > "$res/replay_summary.txt"; cat "$res/replay_summary.txt"
[ "$(grep -h "^# library" "$res"/replay_*.csv | sort -u)" = "# library $G4P/lib/libG4processes.so" ] || stop "replay: other Geant4 libraries"
[ "$(grep -c "differ=0 " "$res/replay_summary.txt")" = 12 ] || stop "replay: not all 12 runs identical"
for mm in 256 128 64 32 16; do perf record -e cycles:u -F 17 --call-graph dwarf,16384 -m $mm -o "$scr/try.data" -- true > "$scr/try.log" 2>&1 && break; mm=0; done
[ "$mm" != 0 ] || stop "perf does not work here"
stamp "replay under perf"
taskset -c 0 perf record -e cycles:u -F 2999 --call-graph dwarf,8192 -m $mm -o "$res/perf_replay.data" -- \
    "$here/stack/run_in_image.sh" "$C/g5_cascade_replay" run "$man" "$res/corpus.bin" original 10 > "$res/replay_perf.csv" 2> "$res/perf_replay.log" || stop "perf replay"

# ---- 5. profile of the official pool ----
unset G5_PRELOAD; export G5_DD4HEP_PREFIX="$DDP"
stamp "official pool under perf"
G5_PRELOAD="$preload" perf record -e cycles:u -F "${C_PERF_FREQ:-7}" --call-graph dwarf,8192 -m $mm -o "$res/perf_pool.data" -- \
    "$here/stack/run_in_image.sh" python3 "$here/bench/bench.py" throughput --input "$G5_INPUT" --same-events --result "$res/pool_perf.json" --out-dir "$scr/perf" \
    --procs 16 --threads 16 --events-per-proc "$PEV" --seed 3001 --pin compact "${opts[@]}" --label "cascade perf" > "$res/pool_perf.log" 2> "$res/perf_pool.log" || stop "perf pool"
python3 -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["pool"]["all_ok"] is not True)' "$res/pool_perf.json" || stop "perf pool failed"
ls -la "$res"/perf_*.data
stamp "node done"
