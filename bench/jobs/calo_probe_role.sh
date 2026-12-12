#!/usr/bin/env bash
# calo_cells without stored positions and with flat contribution lists (bench/chain/calo_cells_v2.py), on published chunks
# (G5_PROBE_SRC, default the two chunks on scratch: 2,000 events, 20 files). One node:
#   1. the compact copy of all tables with the per-column choice at zstd level 9 (compact_copy.py --choose), as the reference
#   2. the position table from DD4hep for the cell ids of these chunks, with the share of bit-identical positions per detector
#   3. calo_cells in the new layout, with the per-column choice at level 9, read back and compared with the published table
#   4. truth/particles in the layout of particles_v2.py, the same way
#   5. calo_clusters in the layout of calo_clusters_v2.py, written with the published calo_cells and read back with the
#      calo_cells files of step 3
#   6. the precision study on the first chunk (precision.py, analysis only), and the total of all tables with the new layouts
# G5_PROBE_REF=<compact_ref.json of an earlier job on the same chunks>: step 1 is taken from that file instead of rerun.
# Output goes to G5_PROBE_OUT and is removed after the checks; on a failed check it is kept and the job stops.
#   calo_probe_role.sh <result dir>   (a role of bench/jobs/wp8_job.sh)   G5_DRYRUN=1: input checks and two container starts (event ids, imports)
# Without G5_DRYRUN the job first runs the dry pass on the compute node (into <result dir>/dry) and stops if it fails.
# Time: job 63069361 (2,000 events, G5_PROBE_REF set) needed 17.5 min from the role's start: dry pass 0.5, positions 3.1,
# calo_cells 2.0, truth/particles 2.8, calo_clusters 6.1, precision 3.0. Step 1 adds 2 min (job 63068247). The role
# refuses to start with less than G5_PROBE_NEED minutes left (default 22 with G5_PROBE_REF, 24 without, about 25% over
# the measured time); submit with -t 00:24:00 or 00:26:00 to allow for the wrapper's setup.
set -o pipefail
res="${1:?result dir}"; mkdir -p "$res"; dry=""; [ "${G5_DRYRUN:-0}" != 1 ] || dry=1
if [ -z "$dry" ] && [ -n "${SLURM_JOB_ID:-}" ]; then
    need="${G5_PROBE_NEED:-$([ -n "${G5_PROBE_REF:-}" ] && echo 22 || echo 24)}"
    left="$(squeue -h -j "$SLURM_JOB_ID" -o %L)" || { echo "squeue failed for job $SLURM_JOB_ID"; exit 1; }
    python3 - "$left" "$need" <<'P' || { echo "time left '$left', below the $need min this probe needs or not readable; resubmit with a longer -t"; exit 1; }
import math, re, sys
t, need = sys.argv[1].strip(), float(sys.argv[2])
if not math.isfinite(need) or need <= 0:
    sys.exit("G5_PROBE_NEED must be a positive number of minutes")
if t == "UNLIMITED":
    sys.exit(0)
m = re.fullmatch(r"(?:(\d+)-)?(?:(\d+):)?(?:(\d+):)?(\d+)", t)
if not m:
    sys.exit("time left not readable: %r" % t)
d, a, b, sec = m.groups()
h, mi = (int(a), int(b)) if b is not None else (0, int(a or 0))
mins = (int(d or 0) * 24 + h) * 60 + mi + int(sec) / 60
print("time left %.1f min, needed %g" % (mins, need)); sys.exit(mins < need)
P
fi
if [ -z "$dry" ]; then
    G5_DRYRUN=1 timeout 300 bash "${BASH_SOURCE[0]}" "$res/dry" > "$res/dry.log" 2>&1 || { echo "dry pass failed:"; tail -20 "$res/dry.log"; exit 1; }
    echo "dry pass ok: $(tail -1 "$res/dry.log")"
fi
export G5_NO_G4DATA=1; source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
d="$(mktemp -d "${G5_TMP:-/tmp}/g5_no_g4data.XXXXXX")" || { echo "mktemp failed"; exit 1; }
export G5_G4DATA="$d"; trap 'rmdir "$G5_G4DATA"' EXIT
SRC="${G5_PROBE_SRC:-/pscratch/sd/d/danieltm/geant5_wp8/prof_62932391/pkg/parquet}"; EVENTS="${G5_PROBE_EVENTS:-2000}"; CHUNKS="${G5_PROBE_CHUNKS:-2}"
OUTROOT="${G5_PROBE_OUT:?output root, on CFS}"; here="$G5_REPO_DIR/bench/chain"; export G5_MOUNTS="$G5_MOUNTS:$OUTROOT:$SRC"
O="$OUTROOT/calo_probe_${SLURM_JOB_ID:-dry}"; [ ! -e "$O" ] || { echo "$O exists"; exit 1; }
python3 - "$SRC" "$CHUNKS" <<'P' || { echo "not $CHUNKS files in every table"; exit 1; }
import collections, os, sys
c = collections.Counter(os.path.relpath(r, sys.argv[1]) for r, _, fs in os.walk(sys.argv[1]) for f in fs if f.endswith(".parquet"))
print("files per table:", dict(c)); sys.exit(len(c) != 10 or set(c.values()) != {int(sys.argv[2])})
P
inimage python3 "$here/published_rows.py" "$SRC" --events "$EVENTS" | tee "$res/rows.txt" || { echo "input tables or event ids not as expected"; exit 1; }
echo "input $SRC: $EVENTS events in $CHUNKS chunks per table; output under $O; code $G5_GIT_COMMIT" | tee "$res/inputs.txt"
if [ -n "$dry" ]; then
    inimage python3 -c "import sys; sys.path.insert(0, sys.argv[1]); import calo_cells_v2, calo_probe, compact_copy, particles_v2, calo_clusters_v2, precision, storage_total; import ROOT; from dd4hep import Detector; print('imports ok')" "$here"; exit $?
fi
mkdir -p "$O" || exit 1
fail() { echo "FAILED: $*, output kept in $O"; exit 1; }
if [ -n "${G5_PROBE_REF:-}" ]; then
    cp "$G5_PROBE_REF" "$res/compact_ref.json" && echo "reference taken from $G5_PROBE_REF" | tee "$res/summary.txt" || fail "reference copy"
else
    stamp "reference: compact copy of all tables, per column, level 9"
    inimage python3 "$here/compact_copy.py" "$SRC" "$O/ref" --result "$res/compact_ref.json" --events "$EVENTS" --rows-per-file $((EVENTS / CHUNKS)) \
        --procs 20 --level 9 --choose | tee "$res/summary.txt" || fail "reference compact copy"
    rm -rf "$O/ref"
fi
stamp "position table from DD4hep"
inimage python3 "$here/calo_cells_v2.py" positions "${G5_PROBE_COMPACT:-/opt/odd/xml/OpenDataDetector.xml}" "$SRC"/reco/calo_cells/*.parquet -o "$O/positions.parquet" --stats "$res/positions.json" \
    | tee -a "$res/summary.txt" || fail "positions"
stamp "calo_cells in the new layout, level 9"
inimage python3 "$here/calo_probe.py" "$SRC/reco/calo_cells" "$O/positions.parquet" "$O/v2" --result "$res/calo_v2.json" --events "$EVENTS" \
    --rows-per-file $((EVENTS / CHUNKS)) --level 9 --procs "$CHUNKS" | tee -a "$res/summary.txt" || fail "calo_cells v2"
rm -f "$O/positions.parquet"
stamp "truth/particles in the new layout, level 9"
inimage python3 "$here/calo_probe.py" "$SRC/truth/particles" - "$O/pv2" --layout particles --result "$res/particles_v2.json" --events "$EVENTS" \
    --rows-per-file $((EVENTS / CHUNKS)) --level 9 --procs "$CHUNKS" | tee -a "$res/summary.txt" || fail "truth/particles v2"
rm -rf "$O/pv2"
stamp "calo_clusters in the new layout, level 9"
inimage python3 "$here/calo_probe.py" "$SRC/reco/calo_clusters" - "$O/clv2" --layout clusters --cells-published "$SRC/reco/calo_cells" \
    --cells-stored "$O/v2" --result "$res/clusters_v2.json" --events "$EVENTS" --rows-per-file $((EVENTS / CHUNKS)) --level 9 --procs "$CHUNKS" \
    | tee -a "$res/summary.txt" || fail "calo_clusters v2"
rm -rf "$O/clv2" "$O/v2"; rmdir "$O" || fail "$O not empty"
stamp "precision study, first chunk"
chunk="$(basename "$(ls "$SRC"/reco/calo_cells/*.parquet | head -1)" | awk -F. '{print $(NF-1)}')"
inimage python3 "$here/precision.py" "$SRC" --chunk "$chunk" --result "$res/precision.json" --procs 16 | tee -a "$res/summary.txt" || fail "precision"
inimage python3 "$here/storage_total.py" "$res/compact_ref.json" reco/calo_cells="$res/calo_v2.json" truth/particles="$res/particles_v2.json" \
    reco/calo_clusters="$res/clusters_v2.json" > "$res/total.txt" || fail "total"
tail -1 "$res/total.txt" | tee -a "$res/summary.txt"
stamp "done"
