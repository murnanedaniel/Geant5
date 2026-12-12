#!/usr/bin/env bash
# One node: record SampleScattering calls in the official configuration and replay them scalar and in 4 AVX2 lanes
# (docs/benchmarks/simd_events.md).
#   msc_screen_node.sh <result dir> <corpus dir>
# 1. build     libGeant5MscCapture.so and g5_msc_replay against the official Geant4 (bench/msc/build.sh)
# 2. identity  16 processes x 1 thread x 1 event, without and with the capture recording; the events must be bit-identical.
#              The recording arm also counts the msc and fluctuation calls of every event.
# 3. corpus    whole windows of the records, at most M_CALLS calls, kept in <corpus dir>
# 4. check     one copy of each replay over the whole corpus: every output and engine state equal to the record
# 5. timing    M_LOADS copies at once (one per logical CPU from 0), M_REPS alternations of scalar and lanes, M_PASSES passes each
# Needs T_TAR (official build), T_PLUGIN (official plugin directory), G5_INPUT. G5_SCRATCH must be on the node's /tmp.
set -uo pipefail
res="${1:?result dir}"; corpus_dir="${2:?corpus dir}"; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
mkdir -p "$res" "${G5_SCRATCH:?}" "$corpus_dir"; res="$(cd "$res" && pwd)"
unset G5_PLUGIN_PATH G5_PRELOAD G5_STEERING_ARGS; export G5_REPO_DIR="$here"; source "$here/bench/jobs/node_setup.sh"
: "${T_TAR:?}" "${T_PLUGIN:?}" "${G5_INPUT:?}"
case "$G5_SCRATCH" in /tmp/*) ;; *) echo "G5_SCRATCH must be on /tmp"; exit 2 ;; esac
FRAC="${M_FRACTION:-0.004}"; WIN="${M_WINDOW:-2048}"; MAXREC="${M_MAX:-65536}"; NCALLS="${M_CALLS:-300000}"
PASSES="${M_PASSES:-20}"; BLOCK="${M_BLOCK:-1024}"; REPS="${M_REPS:-3}"; LOADS="${M_LOADS:-256 128}"
I=/tmp/g5install; mkdir -p "$I"; scr="$(mktemp -d "$G5_SCRATCH/msc.XXXXXX")"
stop() { stamp "STOPPED: $*"; exit 1; }
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
opts=(--slab-walk both --steering-arg=--electron-manager --steering-arg=lean --steering-arg=--zero-field --steering-arg=on
      --steering-arg=--constant-field --steering-arg=on --steering-arg=--ui "--steering-arg=/run/eventModulo~1"
      --late-limit 25.5 --readout-window 25 --steering-arg=--late-finish --steering-arg=hit
      --steering-arg=--em-settings --steering-arg=deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3)
for d in $(tar -tf "$T_TAR" | cut -d/ -f1 | sort -u); do [ -d "$I/$d" ] || tar -xf "$T_TAR" -C "$I" "$d" || stop "unpacking"; done
b="$(tar -tf "$T_TAR" | cut -d/ -f1 | sort -u | sed -n 's/-g4$//p')"
G4P="$I/$b-g4"; DDP="$I/$b-dd4hep"
preload="$(ls "$G4P"/lib/libG4*.so | paste -sd:):$tbb"
export G5_G4_PREFIX="$G4P" G5_DD4HEP_PREFIX="$DDP"

# ---- 1. build ----
stamp "build"
# The component list loads the library, and the official libG4processes uses initial-exec TLS: preload it as the pools do.
C="$res/msc_lib"; G5_PRELOAD="$preload" inimage "$here/bench/msc/build.sh" "$C" "$scr/mbuild" > "$res/build.log" 2>&1 || { tail -20 "$res/build.log"; stop "build"; }
{ git -C "$here" rev-parse HEAD; git -C "$here" status --short; hostname; sha256sum "$T_TAR" "$T_PLUGIN/libGeant5Bench.so" "$C"/* "$G5_INPUT" \
    "$here/stack/patches/geant4/screen/urban-msc-lanes.patch"; } > "$res/code.txt"
export G5_PLUGIN_PATH="$T_PLUGIN:$C"

# ---- 2. identity and record ----
pool() { # pool <tag> <capture spec or -> [bench options]
    local t="$1" spec="$2"; shift 2
    local extra=(); [ "$spec" = - ] || extra=(--steering-arg=--msc-capture "--steering-arg=$scr/cap_$t$spec")
    stamp "pool $t: 16 x 1 x 1, capture ${spec}"
    G5_PRELOAD="$preload" bench throughput --input "$G5_INPUT" --same-events --result "$res/pool_$t.json" --out-dir "$scr/$t" --procs 16 --threads 1 \
        --events-per-proc 1 --seed 3001 --pin compact "${opts[@]}" "${extra[@]}" "$@" --label "msc $t" > "$res/pool_$t.log" 2>&1
    (cd "$scr/$t" && grep -HE "G5_(WINDOW|READOUT|SLAB_WALK [gn].*tracks|ELECTRON_MANAGER|ZERO_FIELD|CONSTANT_FIELD|LIBS|DDSIM_DONE|EM_DROP|EM_SETTINGS stopped|MSC)" w*/log.txt) | cut -c1-400 > "$res/logs_$t.txt"
    python3 -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["pool"]["all_ok"] is not True)' "$res/pool_$t.json" || { tail -qn 3 "$scr/$t"/w*/log.txt | head -20; stop "pool $t failed"; }
    [ "$(grep -c "G5_LIBS geant4=$G5_G4_PREFIX/lib dd4hep=$G5_DD4HEP_PREFIX/lib" "$res/logs_$t.txt")" = 16 ] || stop "pool $t: other libraries"
    [ "$(grep -lE "G5_EM_SETTINGS stopped_when_made=[1-9]" "$scr/$t"/w*/log.txt | wc -l)" = 16 ] || stop "pool $t: the drop did not act in every process"
    if [ "$spec" != - ]; then
        [ "$(grep -c "G5_MSC installed" "$res/logs_$t.txt")" = 16 ] || stop "pool $t: the capture is not installed in every process"
        grep -q "G5_MSC REFUSED" "$res/logs_$t.txt" && stop "pool $t: $(grep -m1 "REFUSED" "$res/logs_$t.txt")"
        mkdir -p "$res/cap_$t"; cp "$scr/cap_$t"/counts_*.txt "$res/cap_$t/"
    fi
}
fingerprint() { # fingerprint <tag>: all events of the pool, then its edm4hep files (written by this job on /tmp) are removed
    local t="${1:?}"
    inimage bash -c 'set -o pipefail; ls "$0"/*/edm4hep.root | xargs -P 32 -I{} sh -c "python3 $1/bitwise.py fingerprint {} -o {}.fp.json > /dev/null" \
        && python3 $1/bitwise.py merge "$0"/*/edm4hep.root.fp.json -o "$2"' "$scr/$t" "$here/bench/gate" "$scr/fp_$t.json" && [ -s "$scr/fp_$t.json" ] || stop "$t: no fingerprint"
    rm -f -- "${scr:?}/${t:?}"/*/edm4hep.root
}
pool plain - --keep-output; fingerprint plain
pool rec ",record=$FRAC,window=$WIN,max=$MAXREC" --keep-output; fingerprint rec
inimage python3 "$here/bench/gate/bitwise.py" compare "$scr/fp_plain.json" "$scr/fp_rec.json" --json "$res/bitwise_plain_rec.json" > "$res/bitwise_plain_rec.txt" 2>&1 \
    || stop "recording changes the events: $(tail -1 "$res/bitwise_plain_rec.txt")"
python3 -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["events_compared"] != 16)' "$res/bitwise_plain_rec.json" || stop "not all 16 events compared"
stamp "identity plain rec: 16 events, $(tail -1 "$res/bitwise_plain_rec.txt")"
python3 - "$res/cap_rec" > "$res/counts_summary.txt" <<'P' || stop "counts"
import glob, sys
rows = []
for f in sorted(glob.glob(sys.argv[1] + "/counts_*.txt")):
    rows += [list(map(int, l.split())) for l in open(f) if not l.startswith("#")]
ev = [r for r in rows if r[0] >= 0]
names = "limit scatter fluct glandz limit_other scatter_other fluct_other recorded".split()
print("events", len(ev))
for i, n in enumerate(names, 1):
    v = [r[i] for r in ev]
    print("%-14s mean_per_event %.1f min %d max %d total %d" % (n, sum(v) / max(1, len(v)), min(v), max(v), sum(v)))
P
cat "$res/counts_summary.txt"
[ "$(sed -n 's/^events //p' "$res/counts_summary.txt")" = 16 ] || stop "counts of 16 events expected"

# ---- 3. corpus ----
corpus="$scr/corpus.bin"
inimage "$C/g5_msc_replay" select "$corpus" "$NCALLS" "$scr/cap_rec"/rec_*.bin > "$res/select.txt" 2>&1 || { cat "$res/select.txt"; stop "select"; }
cat "$res/select.txt"
cp "$corpus" "$corpus_dir/corpus.bin" && (cd "$corpus_dir" && sha256sum corpus.bin > corpus.sha256) || stop "keeping the corpus"

# ---- 4. check ----
stamp "check"
export G5_PRELOAD="$tbb"; unset G5_DD4HEP_PREFIX
for m in scalar lanes; do
    taskset -c 0 "$here/stack/run_in_image.sh" "$C/g5_msc_replay" run "$corpus" $m 1 "$BLOCK" > "$res/check_$m.txt" 2>&1 || { tail -15 "$res/check_$m.txt"; stop "check $m: outputs differ"; }
    grep SUMMARY "$res/check_$m.txt"
done

# ---- 5. timing ----
# All copies run inside one container so that the start of the image does not load the node.
cat > "$scr/copies.sh" <<'EOS'
#!/usr/bin/env bash
# copies.sh <replay> <corpus> <mode> <passes> <block> <copies> <out prefix>
rp="$1" corpus="$2" mode="$3" passes="$4" block="$5" n="$6" out="$7"
for ((c = 0; c < n; c++)); do taskset -c $c "$rp" run "$corpus" "$mode" "$passes" "$block" > "$out.$c.txt" 2>&1 & done
wait
EOS
chmod +x "$scr/copies.sh"
for L in $LOADS; do
    for r in $(seq 1 "$REPS"); do
        for m in scalar lanes; do
            stamp "timing load=$L rep=$r $m"
            mkdir -p "$scr/t"
            inimage "$scr/copies.sh" "$C/g5_msc_replay" "$corpus" $m "$PASSES" "$BLOCK" "$L" "$scr/t/${L}_${r}_$m"
            grep -h SUMMARY "$scr/t/${L}_${r}_$m".*.txt | sed "s/^/load=$L rep=$r /" >> "$res/timing.txt"
            [ "$(grep -h SUMMARY "$scr/t/${L}_${r}_$m".*.txt | grep -c " differ=0 engine_differ=0 ")" = "$L" ] || stop "timing load=$L rep=$r $m: a copy differs or failed"
        done
    done
done
python3 - "$res/timing.txt" > "$res/timing_summary.txt" <<'P'
import collections, statistics, sys
d = collections.defaultdict(list)
for l in open(sys.argv[1]):
    f = dict(kv.split("=", 1) for kv in l.split() if "=" in kv)
    d[(int(f["load"]), f["mode"], int(f["rep"]))].append(float(f["ns_per_call_wall"]))
print("load mode rep copies median_ns_per_call mean_ns_per_call")
med = collections.defaultdict(list)
for k in sorted(d):
    v = d[k]; med[k[:2]].append(statistics.median(v))
    print(k[0], k[1], k[2], len(v), "%.2f %.2f" % (statistics.median(v), statistics.mean(v)))
for L in sorted({k[0] for k in med}):
    s, l = statistics.median(med[(L, "scalar")]), statistics.median(med[(L, "lanes")])
    print("SPEEDUP load=%d scalar_ns=%.2f lanes_ns=%.2f speedup=%.3f" % (L, s, l, s / l))
P
cat "$res/timing_summary.txt"
stamp "node done"
