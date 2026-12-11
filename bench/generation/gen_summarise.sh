#!/usr/bin/env bash
# Physics-gate summaries of all runs of a pack, and the HepMC files dropped where the summary is complete.
#   gen_summarise.sh <pack dir> <summary dir> <id offset>      run id = 1000 * (offset + 1) + run number
set -uo pipefail
pack="${1:?pack dir}"; sum="${2:?summary dir}"; off="$((${3:?offset} + ${G5_ID_OFFSET:-0}))"   # G5_ID_OFFSET: other run ids for a sample that is added to an earlier one
gate="$(cd "$(dirname "${BASH_SOURCE[0]}")/../gate" && pwd)"
export PY="${G5_ANALYSIS_PYTHON:-/global/common/software/nersc/pe/conda-envs/26.11.0/python-3.13/nersc-python/bin/python}"
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 gate pack sum off
mkdir -p "$sum"
one() {
    local k=$1 r="$pack/run_$1" o="$sum/run_$1.parquet" want got
    [ -s "$r/events_0.hepmc.gz" ] || { echo "run $k: no HepMC file"; return 1; }
    want=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["events_out"])' "$r/run.json")
    "$PY" -I "$gate/gen_event_summary.py" "$r/events_0.hepmc.gz" --run $((1000 * (off + 1) + k)) -o "$sum/part_$k.parquet" || return 1
    # The count comes from the file read back, and the summary gets its name before the HepMC file is dropped.
    got=$("$PY" -I -c 'import sys, pandas as pd; print(len(pd.read_parquet(sys.argv[1])))' "$sum/part_$k.parquet") || return 1
    echo "run $k: $got of $want events"
    [ -n "$want" ] && [ "$got" = "$want" ] && mv "$sum/part_$k.parquet" "$o" && rm "$r/events_0.hepmc.gz"
}
export -f one
ls -d "$pack"/run_* | sed 's/.*run_//' | xargs -P "${G5_CHECK_JOBS:-16}" -I{} bash -c 'one {}'
