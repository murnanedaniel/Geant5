#!/usr/bin/env bash
# One node, after the capture and the debug build: the replay of the lowest-priority calls under perf, and the ceilings of the three ideas
# with inline frames (docs/benchmarks/bertini_capture.md).
#   cascade_replay_profile.sh <result dir> <capture result dir> <debug tar>
# 1. the 10,000 calls of lowest priority from the capture's records, replayed 10 times on one core under perf; every call must give the
#    captured hashes, with the official libG4processes.so
# 2. this profile and the capture's pool profile resolved here, where the official libraries sit at the paths they had in the capture
# 3. inline frames from the -g build (bench/cascade/inline_stacks.py), and bench/cascade/bound.py with and without them
# T_TAR: the official build.
set -uo pipefail
res="${1:?result dir}"; cap="${2:?capture dir}"; dbg="${3:?debug tar}"; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
mkdir -p "$res" "${G5_SCRATCH:?}"; res="$(cd "$res" && pwd)"
unset G5_PLUGIN_PATH G5_PRELOAD G5_STEERING_ARGS G5_DD4HEP_PREFIX; export G5_REPO_DIR="$here"; source "$here/bench/jobs/node_setup.sh"
: "${T_TAR:?}"
stop() { stamp "STOPPED: $*"; exit 1; }
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
I=/tmp/g5install; D=/tmp/g5debug; mkdir -p "$I" "$D"
b="$(tar -tf "$T_TAR" | cut -d/ -f1 | sort -u | sed -n 's/-g4$//p')"
[ -d "$I/$b-g4" ] || tar -xf "$T_TAR" -C "$I" "$b-g4" || stop "official build"
tar -xf "$dbg" -C "$D" || stop "debug build"
{ git -C "$here" rev-parse HEAD; hostname; sha256sum "$T_TAR" "$dbg" "$cap/cascade_lib/g5_cascade_replay"; } > "$res/code.txt" 2>&1
export G5_G4_PREFIX="$I/$b-g4" G5_PRELOAD="$tbb"
bin="$cap/cascade_lib/g5_cascade_replay"; man="$(ls "$cap/cap_t3_record"/manifest_*.txt | head -1)"

stamp "replay of the lowest 10,000 calls under perf"
inimage "$bin" select "$res/lowest.bin" 10000 0 "$cap/records"/rec_*.bin > "$res/lowest.csv" 2> "$res/select.txt" || stop "select"
for mm in 256 128 64 32 16; do perf record -e cycles:u -F 17 --call-graph dwarf,8192 -m $mm -o "$G5_SCRATCH/try.data" -- true > "$G5_SCRATCH/try.log" 2>&1 && break; mm=0; done
[ "$mm" != 0 ] || stop "perf does not work here"
taskset -c 0 perf record -e cycles:u -F 2999 --call-graph dwarf,8192 -m $mm -o "$res/lowest.data" -- \
    "$here/stack/run_in_image.sh" "$bin" run "$man" "$res/lowest.bin" original 10 > "$res/lowest_replay.csv" 2> "$res/lowest_perf.log" || stop "replay"
grep -h "SUMMARY" "$res/lowest_replay.csv"
grep -q "differ=0 " "$res/lowest_replay.csv" || stop "replay: calls differ"
[ "$(grep -h "^# library" "$res/lowest_replay.csv")" = "# library $I/$b-g4/lib/libG4processes.so" ] || stop "replay: other Geant4 libraries"

stamp "stacks"
for t in lowest pool; do
    data="$res/lowest.data"; [ $t = pool ] && data="$cap/perf_pool.data"
    perf script -i "$data" -F ip,sym,dso,dsoff 2>/dev/null > "$G5_SCRATCH/${t}_dsoff.txt" || stop "perf script $t"
    sed -E 's/\+0x[0-9a-f]+\)$/)/' "$G5_SCRATCH/${t}_dsoff.txt" > "$res/${t}_raw.txt"
    python3 "$here/bench/cascade/inline_stacks.py" "$D/$b-g4/lib" < "$G5_SCRATCH/${t}_dsoff.txt" > "$res/${t}_inl.txt" || stop "inline $t"
done
grep -c "^x " "$res/lowest_inl.txt" > /dev/null || stop "no inline output"

stamp "ceilings"
args=(--counts "$cap/cap_t2_count" "$cap/cap_t5_count" --plain "$cap/pool_t1_plain.json" "$cap/pool_t6_plain.json"
      --counting "$cap/pool_t2_count.json" "$cap/pool_t5_count.json" --events 2048)
python3 "$here/bench/cascade/bound.py" --stacks "$res/pool_inl.txt" --stacks2 "$res/lowest_inl.txt" --reweight "$res/lowest_inl.txt" "${args[@]}" --json "$res/bound_inline.json" | tee "$res/bound_inline.txt"
python3 "$here/bench/cascade/bound.py" --stacks "$res/pool_raw.txt" --stacks2 "$res/lowest_raw.txt" --reweight "$res/lowest_raw.txt" "${args[@]}" --json "$res/bound_noinline.json" > "$res/bound_noinline.txt"
for f in lowest_inl pool_inl lowest_raw pool_raw; do xz -T 8 "$res/$f.txt"; done
stamp "node done"
