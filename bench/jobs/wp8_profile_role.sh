#!/usr/bin/env bash
# WP8 step 1: where the time of the stages after Geant4 goes. One node, three phases, run one after the other.
#   phase 1  digitisation and tracking, 16 runs x 256 events x 4 threads, outputs on Lustre scratch, on CFS and in
#            memory-backed /tmp, all three at once; plus 4 runs x 8 events (the fixed cost of a run)
#   phase 2  Pandora (4 runs x 256 events, 2 slices of 128; 2 runs x 8 events, 1 slice) under perf, attached to the
#            k4run processes; tables of one run under cProfile and one without; packaging of one chunk under cProfile
#            and one without. All of phase 2 at once.
#   always   /proc/<pid>/io and CPU times of every stage process (bench/chain/procio.py)
# Usage: wp8_profile_role.sh <result dir>
res="${1:?result dir}"
mkdir -p "/tmp/g5_g4data_$USER" && touch "/tmp/g5_g4data_$USER/.complete"
source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
here="$G5_REPO_DIR/bench/chain"; export G5_HERE="$here"
mkdir -p "$res"
export PYTHONWARNINGS=ignore
stamp "wp8 profile, results in $res, commit $G5_GIT_COMMIT, perf_event_paranoid $(cat /proc/sys/kernel/perf_event_paranoid)"
S="$G5_SCRATCH/prof_$SLURM_JOB_ID"; C="$G5_WORK/cfs/prof_$SLURM_JOB_ID"; T="/tmp/g5wp8_$SLURM_JOB_ID"
MNT="$G5_CML_MOUNTS:/tmp"
cfg() { local s="$1" d="$2" o="$3" ev="$4"; shift 4
        python3 "$here/make_config.py" "$s" --runs-dir "$d" --events-per-run "$ev" --out "$o" "$@" > /dev/null; }
stage() { local tag="$1" s="$2" d="$3" c="$4" u="$5" k="$6" ev="$7"; shift 7
          if [ -n "${G5_DRYRUN:-}" ]; then  # check config, inputs and the container command, start nothing
              python3 - "$s" "$d" "$c" "$u" "$res/work_$tag" <<'PY' || echo "DRYRUN FAIL $tag"
import sys, os, yaml, importlib.util
s, d, c, u, w = sys.argv[1:]
yaml.safe_load(open(c))
spec = importlib.util.spec_from_file_location("st", os.environ["G5_HERE"] + "/stage.py"); st = importlib.util.module_from_spec(spec); spec.loader.exec_module(st)
class A: pass
a = A(); a.stage, a.cml_repo, a.cml_setup, a.config, a.runs_dir, a.work = s, os.environ["G5_CML_REPO"], os.environ["G5_CML_SETUP"], c, d, w
for x in st.parse_units(u):
    if s != "package":
        r = os.path.join(d, str(x)); need = {"digi": ["edm4hep.root"], "pandora": ["sim_with_tracks.root"], "tables": ["reco_parts", "edm4hep.root"]}[s]
        for n in need:
            assert os.path.exists(os.path.join(r, n)), "missing " + os.path.join(r, n)
    cmd = st.inner_command(a, x)
print("ok", s, d, u, "|", cmd[-160:])
PY
              return; fi
          python3 "$here/stage.py" "$s" --runs-dir "$d" --config "$c" --units "$u" --concurrency "$k" \
            --events-per-unit "$ev" --work "$res/work_$tag" --result "$res/$tag.json" --label "$tag" --mounts "$MNT" "$@" \
            | tail -1 | cut -c1-400; stamp "stage $tag rc=${PIPESTATUS[0]}"; }
python3 "$here/procio.py" "$res/procio_phase1.json" digi_and_reco.py & PIO=$!; [ -n "${G5_DRYRUN:-}" ] && { sleep 3; kill $PIO; }

# ---- phase 1 ----
stamp "phase 1"
for v in scr cfs tmp; do
    case $v in scr) d="$S/digi_scr/runs";; cfs) d="$C/digi_cfs/runs";; tmp) d="$T/digi_tmp/runs";; esac
    bash "$here/link_runs.sh" "$G5_SRC/golden/runs" "$d" 16
    cfg digi "$d" "$res/cfg_digi_$v.yaml" 256 --set threads=4
    stage digi_$v digi "$d" "$res/cfg_digi_$v.yaml" 0-15 16 256 &
done
d="$S/digi_fix/runs"; bash "$here/link_runs.sh" "$G5_SRC/golden/runs" "$d" 4
cfg digi "$d" "$res/cfg_digi_fix.yaml" 8 --set threads=4
stage digi_fix digi "$d" "$res/cfg_digi_fix.yaml" 0-3 4 8 &
wait $(jobs -p | grep -v "^$PIO$")
kill $PIO; wait $PIO 2>/dev/null
for d in "$S/digi_scr/runs/0" "$C/digi_cfs/runs/0" "$T/digi_tmp/runs/0"; do ls -l "$d" > "$res/ls_$(basename "$(dirname "$(dirname "$d")")").txt" 2>&1; done
cp "$S/digi_scr/runs/0/timing.csv" "$res/timing_digi_scr_run0.csv" 2>/dev/null
cp "$T/digi_tmp/runs/0/timing.csv" "$res/timing_digi_tmp_run0.csv" 2>/dev/null
rm -rf "$T"

# ---- phase 2 ----
stamp "phase 2"
python3 "$here/procio.py" "$res/procio_phase2.json" k4run convert_reco_tables.py package_native_parquet.py & PIO=$!
# Pandora
d="$S/pan/runs"; bash "$here/link_stage.sh" "$G5_SRC/digi_scratch/runs" "$d" 4
cfg pandora "$d" "$res/cfg_pan.yaml" 256 --set events=256 --set processes=2 --set merge_slices=false --set "work_root=$S/pwork"
d2="$S/panfix/runs"; bash "$here/link_stage.sh" "$G5_SRC/digi_scratch/runs" "$d2" 2
cfg pandora "$d2" "$res/cfg_panfix.yaml" 8 --set events=8 --set processes=1 --set merge_slices=false --set "work_root=$S/pworkfix"
stage pan pandora "$d" "$res/cfg_pan.yaml" 0-3 4 256 &
stage panfix pandora "$d2" "$res/cfg_panfix.yaml" 0-1 2 8 &
[ -z "${G5_DRYRUN:-}" ] && ( for i in $(seq 1 120); do
      p=$(pgrep -u "$USER" -f "ODDreconstruction.py.*events=128" | paste -sd, -)
      [ "$(echo "$p" | tr , '\n' | grep -c .)" -ge 8 ] && break; sleep 1; done
  stamp "perf attach to k4run pids $p"
  perf record -e cycles:u -F 499 -p "$p" -o "$S/perf_pan.data" > "$res/perf_pan_record.log" 2>&1 ) &
# tables: link everything of the Pandora run except the tables' own outputs
for u in 0 1; do mkdir -p "$S/tab/runs/$u"
    for e in "$G5_SRC/chain_nm16/runs/$u"/*; do b=$(basename "$e")
        case "$b" in calo_cells|calo_clusters|pfos|particles_full|generator_particles|*.log|timing*) continue;; *.json) [ "$b" = pandora_slices.json ] || continue;; esac
        ln -sfn "$e" "$S/tab/runs/$u/$b"; done; done
cfg tables "$S/tab/runs" "$res/cfg_tab.yaml" 1024
mkdir -p "$res/work_tab_prof/prof"
G5_CPROFILE_DIR="$res/work_tab_prof/prof" stage tab_prof tables "$S/tab/runs" "$res/cfg_tab.yaml" 0 1 1024 &
stage tab_plain tables "$S/tab/runs" "$res/cfg_tab.yaml" 1 1 1024 &
# packaging: the WP3 scratch chain's tables, read in place; parquet written here
python3 - "$G5_WORK/../wp3/runs/chain/62892009/cfg_package_c17_scratch.yaml" "$res/cfg_pkg.yaml" "$S/pkg/parquet" <<'PY'
import sys, yaml
c = yaml.safe_load(open(sys.argv[1])); c["parquet_dir"] = sys.argv[3]; c["_geant5"]["set"] = ["parquet_dir=" + sys.argv[3]]
yaml.safe_dump(c, open(sys.argv[2], "w"), sort_keys=False)
PY
mkdir -p "$res/work_pkg_prof/prof"
G5_CPROFILE_DIR="$res/work_pkg_prof/prof" stage pkg_prof package "$G5_SRC/chain_nm16/runs" "$res/cfg_pkg.yaml" 0 1 1000 &
stage pkg_plain package "$G5_SRC/chain_nm16/runs" "$res/cfg_pkg.yaml" 1 1 1000 &
wait $(jobs -p | grep -v "^$PIO$")
kill $PIO; wait $PIO 2>/dev/null

# ---- reports ----
if [ -n "${G5_DRYRUN:-}" ]; then
    stamp "dry run: one container, 1 event of digitisation"
    d="$S/dry/runs"; bash "$here/link_runs.sh" "$G5_SRC/golden/runs" "$d" 1
    cfg digi "$d" "$res/cfg_dry.yaml" 1 --set threads=1
    G5_DRYRUN= timeout 120 python3 "$here/stage.py" digi --runs-dir "$d" --config "$res/cfg_dry.yaml" --units 0 --concurrency 1 \
        --events-per-unit 1 --work "$res/work_dry" --result "$res/dry.json" --label dry --mounts "$MNT" | tail -1 | cut -c1-300
    stamp "dry run done"; exit 0
fi
stamp "reports"
perf report -i "$S/perf_pan.data" --stdio --no-children --sort dso --percent-limit 0.2 > "$res/perf_pan_dso.txt" 2>/dev/null
perf report -i "$S/perf_pan.data" --stdio --no-children --sort dso,sym --percent-limit 0.3 > "$res/perf_pan_sym.txt" 2>/dev/null
for t in tab pkg; do
    img=localhost/colliderml/reco:20261106; [ $t = pkg ] && img=localhost/colliderml/sw:pr-8-vtxlinks-20261121b
    for f in "$res/work_${t}_prof/prof"/*.prof; do [ -f "$f" ] || continue
        podman-hpc run --rm -v "$res:$res" --entrypoint python3 $img -c "
import pstats,sys
for k in ('cumulative','tottime'):
    print('== sorted by',k); pstats.Stats('$f').sort_stats(k).print_stats(45)" > "${f%.prof}.txt" 2>&1
    done
done
stamp "done"
