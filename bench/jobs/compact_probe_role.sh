#!/usr/bin/env bash
# Compact copy of the two published chunks still on scratch (2,000 events, 20 files) at zstd levels 3, 9 and 15, to predict
# the size and write cost before the storage job. Each copy is checked column by column and removed after its level.
#   compact_probe_role.sh <result dir>   (a role of bench/jobs/wp8_job.sh)   G5_DRYRUN=1: argument check only
res="${1:?result dir}"; mkdir -p "$res"; dry="${G5_DRYRUN:-}"
export G5_NO_G4DATA=1; source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
# no Geant4 here, but the container wrapper mounts G5_G4DATA: give it an empty folder that this job makes and removes
export G5_G4DATA="$(mktemp -d "${G5_TMP:-/tmp}/g5_no_g4data.XXXXXX")" || exit 1; trap 'rmdir "$G5_G4DATA"' EXIT
SRC=/pscratch/sd/d/danieltm/geant5_wp8/prof_62932391/pkg/parquet; here="$G5_REPO_DIR/bench/chain"
O="$G5_SCRATCH/compact_probe_${SLURM_JOB_ID:-dry}"; [ ! -e "$O" ] || { echo "$O exists"; exit 1; }
[ -d "$SRC" ] || { echo "no $SRC"; exit 1; }
if [ -n "$dry" ]; then inimage python3 -c "import ast,sys,pyarrow; ast.parse(open(sys.argv[1]).read()); print(\"parses; pyarrow\", pyarrow.__version__)" "$here/compact_copy.py"; exit $?; fi
mkdir "$O" || exit 1
for L in 3 9 15; do
    stamp "level $L"
    inimage python3 "$here/compact_copy.py" "$SRC" "$O/l$L" --result "$res/compact_l$L.json" --procs 20 --level "$L" | tee -a "$res/summary.txt"
    rc=${PIPESTATUS[0]}; rm -rf "$O/l$L"; [ "$rc" = 0 ] || { echo "level $L: rc $rc"; rmdir "$O"; exit 1; }
done
rmdir "$O"; stamp "done"
