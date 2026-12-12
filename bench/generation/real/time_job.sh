#!/usr/bin/env bash
# Paired timing of the real-emission replay on one otherwise idle node: the unchanged routine (ref) and prototype A
# (cache), alternating, each pass over all recorded points of the five channels, one process at a time on one core.
#   sbatch ... time_job.sh <P directory> <dir with replay, replay_cache> <points dir> <result file> [passes]
set -uo pipefail
P="$1"; B="$2"; pts="$3"; out="$4"; passes="${5:-6}"
cd "$P" || exit 2
echo "job ${SLURM_JOB_ID:-none} host $(hostname) $(date +%FT%T)" > "$out"
for k in $(seq 1 "$passes"); do
  if [ $((k % 2)) = 1 ]; then order="ref cache"; else order="cache ref"; fi
  for v in $order; do
    exe="$B/replay"; [ "$v" = cache ] && exe="$B/replay_cache"
    for c in 62 63 79 80 81; do
      echo "pass $k $v channel $c $(taskset -c 2 "$exe" "$pts/points_GF$c.bin" /dev/null 1 2>&1 | grep -E 'calls|G5HR' | tr '\n' ' ')" >> "$out"
    done
  done
done
