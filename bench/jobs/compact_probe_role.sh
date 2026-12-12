#!/usr/bin/env bash
# Compact copies of published chunks (G5_PROBE_SRC, default the two chunks on scratch: 2,000 events, 20 files), one setting at a
# time (G5_PROBE_SETTINGS, default "fixed:3 fixed:9 choose:9 choose:15"), to measure size and write cost. Each copy is checked
# by compact_copy.py (encodings in the metadata, IPC bytes of every column) and removed after its setting. Output goes to
# G5_PROBE_OUT (default $G5_SCRATCH).
#   compact_probe_role.sh <result dir>   (a role of bench/jobs/wp8_job.sh)   G5_DRYRUN=1: input checks and one container start
res="${1:?result dir}"; mkdir -p "$res"; dry="${G5_DRYRUN:-}"
export G5_NO_G4DATA=1; source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
# no Geant4 here, but the container wrapper mounts G5_G4DATA: give it an empty folder that this job makes and removes
d="$(mktemp -d "${G5_TMP:-/tmp}/g5_no_g4data.XXXXXX")" || { echo "mktemp failed"; exit 1; }
export G5_G4DATA="$d"; trap 'rmdir "$G5_G4DATA"' EXIT
SRC="${G5_PROBE_SRC:-/pscratch/sd/d/danieltm/geant5_wp8/prof_62932391/pkg/parquet}"; EVENTS="${G5_PROBE_EVENTS:-2000}"; NFILES="${G5_PROBE_FILES:-20}"
OUTROOT="${G5_PROBE_OUT:-$G5_SCRATCH}"; here="$G5_REPO_DIR/bench/chain"; export G5_MOUNTS="$G5_MOUNTS:$OUTROOT:$SRC"
O="$OUTROOT/compact_probe_${SLURM_JOB_ID:-dry}"; [ ! -e "$O" ] || { echo "$O exists"; exit 1; }
n="$(python3 -c 'import os,sys; print(sum(f.endswith(".parquet") for _, _, fs in os.walk(sys.argv[1]) for f in fs))' "$SRC")"
[ "$n" = "$NFILES" ] || { echo "$SRC holds $n Parquet files, expected $NFILES"; exit 1; }
CHUNKS="${G5_PROBE_CHUNKS:-2}"   # files per table
python3 - "$SRC" "$CHUNKS" <<'P' || { echo "not $CHUNKS files in every table"; exit 1; }
import collections, os, sys
c = collections.Counter(os.path.relpath(r, sys.argv[1]) for r, _, fs in os.walk(sys.argv[1]) for f in fs if f.endswith(".parquet"))
print("files per table:", dict(c)); sys.exit(set(c.values()) != {int(sys.argv[2])})
P
inimage python3 "$here/published_rows.py" "$SRC" --events "$EVENTS" | tee "$res/rows.txt" || { echo "input tables or event ids not as expected"; exit 1; }
echo "input $SRC: $n files, $EVENTS events per table; output under $O; code $G5_GIT_COMMIT" | tee "$res/inputs.txt"
if [ -n "$dry" ]; then inimage python3 -c "import ast,sys,pyarrow; ast.parse(open(sys.argv[1]).read()); print('parses; pyarrow', pyarrow.__version__)" "$here/compact_copy.py"; exit $?; fi
mkdir -p "$O" || exit 1
for s in ${G5_PROBE_SETTINGS:-fixed:3 fixed:9 choose:9 choose:15}; do
    mode="${s%%:*}"; L="${s##*:}"; extra=(); [ "$mode" = choose ] && extra=(--choose)
    stamp "$mode, level $L"
    inimage python3 "$here/compact_copy.py" "$SRC" "$O/$mode$L" --result "$res/compact_${mode}_l$L.json" --events "$EVENTS" --rows-per-file $((EVENTS / CHUNKS)) --procs 20 --level "$L" "${extra[@]}" | tee -a "$res/summary.txt"
    rc=${PIPESTATUS[0]}; rm -rf "$O/$mode$L"; [ "$rc" = 0 ] || { echo "$mode level $L: rc $rc"; rmdir "$O"; exit 1; }
done
rmdir "$O"; stamp "done"
