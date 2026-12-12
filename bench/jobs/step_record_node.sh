#!/usr/bin/env bash
# One CPU node: the step record and the CPU shares of docs/benchmarks/gpu_step_ceiling.md, on the official build with the drop.
#   step_record_node.sh <result dir> <record dir>
# 1. identity  two pools of S_EVENTS one-thread processes, one event each, the same events and seeds, both with the engine counter
#              preloaded: "plain" without the record, "rec" with it. Whole events are compared bit for bit, and the totals of the
#              engine counter, the slab walk and the lean step loop per worker.
# 2. costmap   the step profiler of bench.py costmap on S_COST_PROCS x S_COST_EVENTS events with the official plugin: the CPU share
#              by particle and subdetector.
# Records are written to the node's /tmp and copied to <record dir>.
set -uo pipefail
res="${1:?result dir}" rec="${2:?record dir}"; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; mkdir -p "$res" "$rec" "${G5_SCRATCH:?}"; res="$(cd "$res" && pwd)"
unset G5_PLUGIN_PATH G5_PRELOAD G5_STEERING_ARGS; export G5_REPO_DIR="$here"; source "$here/bench/jobs/node_setup.sh"
I=/tmp/g5install; mkdir -p "$I"; scr="$(mktemp -d /tmp/g5rec.XXXXXX)"; trap 'rm -rf "${scr:?}"' EXIT
export G5_MOUNTS="$G5_MOUNTS:$rec"
n="${S_EVENTS:-32}"; stop() { stamp "STOPPED: $*"; exit 1; }
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
official=(--slab-walk both --steering-arg=--electron-manager --steering-arg=lean --steering-arg=--zero-field --steering-arg=on
          --late-limit 25.5 --readout-window 25 --steering-arg=--late-finish --steering-arg=hit
          --steering-arg=--constant-field --steering-arg=on
          --steering-arg=--em-settings --steering-arg=deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3)
{ git -C "$here" rev-parse HEAD; git -C "$here" status --short; hostname; } > "$res/code.txt"
sha256sum "${S_TAR:?}" "${S_MT_TAR:?}" "${S_OFFICIAL_PLUGIN:?}/libGeant5Bench.so" "$G5_INPUT" > "$res/inputs.sha256"
tar -xf "$S_TAR" -C "$I" && tar -xf "$S_MT_TAR" -C "$I" || stop "unpacking"
b="$(tar -tf "$S_TAR" | cut -d/ -f1 | sort -u | sed -n 's/-g4$//p')"
pre="$(ls "$I/$b-g4"/lib/libG4*.so | paste -sd:):$tbb"
inimage "$here/bench/plugin/build.sh" "$res/plugin" > "$res/build_plugin.log" 2>&1 || stop "plugin"
inimage g++ -O2 -shared -fPIC -o "$res/libcount_engine.so" "$here/bench/telemetry/count_engine.cpp" -ldl || stop "engine counter"
stamp "built"

pool() { # pool <tag> <plugin> <preload> <first core> <args...>
    local t="$1" plug="$2" extra="$3" core="$4"; shift 4
    ( export G5_G4_PREFIX="$I/$b-g4" G5_DD4HEP_PREFIX="$I/$b-dd4hepmt" G5_PLUGIN_PATH="$plug" G5_PRELOAD="$pre${extra:+:$extra}"
      "$here/stack/run_in_image.sh" python3 "$here/bench/bench.py" throughput --result "$res/pool_$t.json" --out-dir "$scr/$t" --procs "$n" --threads 1 \
          --events-per-proc 1 --pin compact --core-list "$(seq -s, "$core" $((core + n - 1)))" --input "$G5_INPUT" --seed 118701 --keep-output \
          "${official[@]}" "$@" --label "step record $t" ) > "$res/pool_$t.log" 2>&1
    (cd "$scr/$t" && grep -HE "G5_(ENGINE|SLAB_WALK [gn].*tracks|ELECTRON_MANAGER|STEP_RECORD|LIBS|EM_SETTINGS stopped|WINDOW)" w*/log.txt) | cut -c1-400 > "$res/logs_$t.txt"
    python3 -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["pool"]["all_ok"] is not True)' "$res/pool_$t.json" || { tail -qn 5 "$scr/$t"/w*/log.txt | head -30; stop "pool $t failed"; }
    [ "$(grep -c "G5_EM_SETTINGS stopped_when_made=[1-9]" "$res/logs_$t.txt")" = "$n" ] || stop "pool $t: the drop was not on in every process"
}
fingerprint() {
    inimage bash -c 'set -o pipefail; ls "$0"/*/edm4hep.root | xargs -P 32 -I{} sh -c "python3 $1/bitwise.py fingerprint {} -o {}.fp.json > /dev/null" \
        && python3 $1/bitwise.py merge "$0"/*/edm4hep.root.fp.json -o "$2"' "$scr/$1" "$here/bench/gate" "$scr/fp_$1.json" && [ -s "$scr/fp_$1.json" ] || stop "no fingerprint of $1"
    gzip -c "$scr/fp_$1.json" > "$res/fp_$1.json.gz"; rm -f "${scr:?}/$1"/w*/edm4hep.root
}

# 1. identity and record, the two pools side by side on cores 0.. and 64..
mkdir -p "$scr/records"
pool plain "$res/plugin" "$res/libcount_engine.so" 0 & p1=$!
pool rec "$res/plugin" "$res/libcount_engine.so" 64 --steering-arg=--step-record --steering-arg="$scr/records/" & p2=$!
wait $p1 || stop "plain"; wait $p2 || stop "rec"
stamp "pools done: $(grep -h G5_STEP_RECORD "$res/logs_rec.txt" | head -2)"
fingerprint plain; fingerprint rec
inimage python3 "$here/bench/gate/bitwise.py" compare "$scr/fp_plain.json" "$scr/fp_rec.json" --json "$res/bitwise_plain_rec.json" > "$res/bitwise_plain_rec.txt" 2>&1
stamp "bitwise: $(tail -1 "$res/bitwise_plain_rec.txt")"
for t in plain rec; do sed -E 's|^[^:]*/(w[0-9]+)/log.txt:|\1 |' "$res/logs_$t.txt" | grep -E "G5_(ENGINE|SLAB_WALK|ELECTRON_MANAGER)" | sort > "$scr/counts_$t.txt"; done
if diff -q "$scr/counts_plain.txt" "$scr/counts_rec.txt" > /dev/null; then stamp "engine, walk and step counts identical in all workers ($(wc -l < "$scr/counts_rec.txt") lines)"
else diff "$scr/counts_plain.txt" "$scr/counts_rec.txt" | head -20 > "$res/counts_diff.txt"; stamp "COUNTS DIFFER, see counts_diff.txt"; fi
cp "$scr/counts_plain.txt" "$res/counts_plain.txt"; cp "$scr/counts_rec.txt" "$res/counts_rec.txt"
cp -r "$scr/records" "$rec/" && du -sh "$rec/records" | tee "$res/record_size.txt"
for d in "$scr/rec"/w*/; do cp "$d/bench.json" "$res/rec_$(basename "$d").json" 2>/dev/null; done
for d in "$scr/plain"/w*/; do cp "$d/bench.json" "$res/plain_$(basename "$d").json" 2>/dev/null; done
rm -rf "${scr:?}/records" "${scr:?}/plain" "${scr:?}/rec"

# 2. CPU shares with the official plugin
( export G5_G4_PREFIX="$I/$b-g4" G5_DD4HEP_PREFIX="$I/$b-dd4hepmt" G5_PLUGIN_PATH="$S_OFFICIAL_PLUGIN" G5_PRELOAD="$pre"
  "$here/stack/run_in_image.sh" python3 "$here/bench/bench.py" costmap --result "$res/costmap.json" --out-dir "$scr/cost" --procs "${S_COST_PROCS:-64}" \
      --events-per-proc "${S_COST_EVENTS:-4}" --input "$G5_INPUT" --seed 118701 "${official[@]}" --label "step record costmap" ) > "$res/costmap.log" 2>&1 || stamp "costmap failed: $(tail -3 "$res/costmap.log")"
stamp "done"
