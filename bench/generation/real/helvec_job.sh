#!/usr/bin/env bash
# Screen A (docs/benchmarks/generation_helicity_simd.md): build the replay of the six real-emission routines with helicity
# reuse A (cache) and with four helicities per call on top of A (vec), check the 10,000 recorded points bit for bit, and
# time both builds alternating on one core of an otherwise idle node.
#   sbatch ... helvec_job.sh <dir with matrix_[1-6]_cache.f, rmc.o, replay_rep.f> <P0_gg_ttxgg build dir> <points dir>
#       <work dir> <result dir> [passes]
#SBATCH -J g5-helvec
set -uo pipefail
src="$1"; P="$2"; pts="$3"; work="$4"; res="$5"; passes="${6:-6}"
repo="${G5_REPO_DIR:?}"; here="$repo/bench/generation/real"
say() { echo "$(date +%T) $*"; }
for f in "$src"/matrix_{1,2,3,4,5,6}_cache.f "$src/rmc.o" "$here/replay_rep6.f" "$P/splitorders_stuff.o" \
         "$P/../../Source/DHELAS/FFV1_0.f" "$pts"/points_GF{62,63,79,80,81}.bin; do
    [ -e "$f" ] || { say "pre-flight: $f missing"; exit 2; }
done
mkdir -p "$work" "$res" || exit 2
say "job ${SLURM_JOB_ID:-none} on $(hostname), commit $(git -C "$repo" rev-parse HEAD)"
cp "$src"/matrix_{1,2,3,4,5,6}_cache.f "$src/rmc.o" "$work/" && cp "$here/replay_rep6.f" "$work/replay_rep.f" || exit 2
for k in 1 2 3 4 5 6; do
    python3 "$here/helvec.py" "$work/matrix_${k}_cache.f" "$k" "$work/matrix_${k}_vec.f" || exit 1
done | tee "$res/generate.txt" || exit 1
python3 "$here/helvec_helas.py" "$P/../../Source/DHELAS" "$work/helas_vec.f" FFV1_0 VVV1_0 VVVV1_0 VVVV3_0 VVVV4_0 \
    | tee -a "$res/generate.txt" || exit 1
cat > "$work/build.sh" <<S
set -eu
cd "$work"
F="-O3 -march=znver3 -ffp-contract=off -ffixed-line-length-132 -fno-automatic -mcmodel=medium -fno-common -fPIC"
gfortran --version | head -1
gfortran \$F -I"$P" -c replay_rep.f -o replay_rep.o
gfortran \$F -c helas_vec.f -o helas_vec.o
for m in cache vec; do
  for k in 1 2 3 4 5 6; do
    s=\$(date +%s); gfortran \$F -I"$P" -c matrix_\${k}_\$m.f -o matrix_\${k}_\$m.o; echo "compiled matrix_\${k}_\$m in \$((\$(date +%s) - s)) s"
  done
  extra=""; [ \$m = vec ] && extra=helas_vec.o
  gfortran -static-libgfortran -static-libgcc -o replay_\$m replay_rep.o rmc.o matrix_[1-6]_\$m.o \$extra "$P"/splitorders_stuff.o \
      -L"$P/../../lib" -ldhelas -lmodel -lgeneric
done
objdump -d matrix_1_vec.o | grep -c ymm | sed 's/^/ymm instructions in matrix_1_vec.o: /'
objdump -d helas_vec.o | grep -c ymm | sed 's/^/ymm instructions in helas_vec.o: /'
objdump -d matrix_1_cache.o | grep -c ymm | sed 's/^/ymm instructions in matrix_1_cache.o: /'
echo built
S
say "build in the image"
G5_G4DATA=/tmp G5_MOUNTS="$work:$P/../..:$src" "$repo/stack/run_in_image.sh" bash "$work/build.sh" > "$res/build.txt" 2>&1 \
    || { say "build failed"; tail -20 "$res/build.txt"; exit 1; }
say "identity"
cd "$P" || exit 2
for c in 62 63 79 80 81; do
    for v in cache vec; do
        echo "channel $c $v $("$work/replay_$v" "$pts/points_GF$c.bin" "$work/out_${v}_$c.bin" 1 2>&1 | grep -E 'calls' | tr '\n' ' ')"
    done
    if cmp -s "$work/out_cache_$c.bin" "$work/out_vec_$c.bin"; then echo "channel $c: results of cache and vec identical"
    else echo "channel $c: results of cache and vec DIFFER"; fi
done > "$res/identity.txt"
cat "$res/identity.txt"
if grep -q 'DIFFER' "$res/identity.txt" || grep -E '^channel [0-9]+ (cache|vec) calls' "$res/identity.txt" | grep -vq 'differing        0'; then
    say "identity failed"; fail=1
fi
say "timing, $passes passes"
echo "job ${SLURM_JOB_ID:-none} host $(hostname) $(date +%FT%T)" > "$res/timing.txt"
for k in $(seq 1 "$passes"); do
    if [ $((k % 2)) = 1 ]; then order="cache vec"; else order="vec cache"; fi
    for v in $order; do
        for c in 62 63 79 80 81; do
            echo "pass $k $v channel $c $(taskset -c 2 "$work/replay_$v" "$pts/points_GF$c.bin" /dev/null 1 2>&1 | grep -E 'calls' | tr '\n' ' ')" >> "$res/timing.txt"
        done
    done
done
# Optional: the official process (G5_OFFICIAL_TGZ) with A and this change applied, P0_gg_ttxgg compiled through its own
# makefile in the image, to check the build step before a run of the official layout.
if [ -n "${G5_OFFICIAL_TGZ:-}" ]; then
    say "official build check"
    rm -rf "$work/off" && mkdir -p "$work/off" && tar --no-same-owner -xzf "$G5_OFFICIAL_TGZ" -C "$work/off" || exit 2
    cat > "$work/off.sh" <<S
set -eu
cd "$work/off"
python3 "$here/apply_helreuse.py" madgraph_process
python3 "$here/apply_helvec.py" madgraph_process
cd madgraph_process/SubProcesses/P0_gg_ttxgg
s=\$(date +%s); make madevent_mintMC > make_helvec.log 2>&1; echo "make rc=\$? in \$((\$(date +%s) - s)) s"
ls -la madevent_mintMC
S
    G5_G4DATA=/tmp G5_MOUNTS="$work:$(dirname "$G5_OFFICIAL_TGZ")" "$repo/stack/run_in_image.sh" bash "$work/off.sh" \
        > "$res/official_build_check.txt" 2>&1 || fail=1
    tail -3 "$res/official_build_check.txt"
fi
say "done"
exit "${fail:-0}"
