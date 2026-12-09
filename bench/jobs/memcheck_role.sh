#!/usr/bin/env bash
# Memory of the exact patches against the unpatched build, all on one node at the same time.
# Usage: memcheck_role.sh memcheck <result dir>   (one node of bench/jobs/exact_job.sh)
#
# Four pools side by side, each 4 processes x 8 threads on a quarter of the cores (interleaved
# core by core), every process simulating the first G5_MEM_EVENTS golden events (default 128)
# with seed 3001 + worker:
#   control          DD4hep from source, unpatched
#   truth            DD4hep with the truth-handler patch
#   truth-noadopt    the same patch without its change to Geant4ParticleMap::adopt
#                    (bench/jobs/memtest/truth-handler-no-adopt-move.patch)
#   all3             Geant4 with the cross-section patch and DD4hep built against it with the
#                    truth-handler and collection-id patches
# The first three run on the image's Geant4. Output: mem_summary.txt (peak RSS per process and
# per pool) and one result file per pool.
res="${2:?result dir}/memcheck"
source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
src="${G5_SOURCES:?set G5_SOURCES to the directory of stack/fetch_sources.sh}"
scr="$G5_SCRATCH/${SLURM_JOB_ID:-nojob}/memcheck"
mkdir -p "$res" "$scr" /tmp/g5src /tmp/g5build /tmp/g5install; cd "$scr"
P="$G5_REPO_DIR/stack/patches"
T="$P/dd4hep/truth-handler-path-compression.patch"
S="$P/dd4hep/sd-collection-id-cache.patch"
X="$P/geant4/hadronic-xs-material-cache.patch"
V="$G5_REPO_DIR/bench/jobs/memtest/truth-handler-no-adopt-move.patch"
export G5_BUILD_JOBS=64 G5_DD4HEP_PATCHES=0
stamp "role memcheck, results in $res, commit $G5_GIT_COMMIT"
sha256sum "$T" "$S" "$X" "$V" > "$res/patches.sha256"

dd() {  # dd <tag> <Geant4 prefix or empty> [patch...]
    local tag="$1" g4="$2"; shift 2
    local tree="/tmp/g5src/mem-dd4hep-$tag"
    rm -rf "$tree" "/tmp/g5build/mem-dd4hep-$tag" "/tmp/g5install/mem-dd4hep-$tag"
    "$G5_REPO_DIR/stack/patch_source.sh" "$src/DD4hep" "$tree" "$@" > "$res/patch_apply_$tag.log" 2>&1 \
        || { echo "build_$tag rc=patch" > "$res/build_$tag.status"; return 1; }
    local t0; t0=$(date +%s)
    G5_G4_PREFIX="$g4" inimage "$G5_REPO_DIR/stack/build_dd4hep.sh" "$tree" "/tmp/g5build/mem-dd4hep-$tag" \
        "/tmp/g5install/mem-dd4hep-$tag" > "$res/build_$tag.log" 2>&1
    echo "build_$tag rc=$? wall_s=$(( $(date +%s) - t0 ))" > "$res/build_$tag.status"
}
dd control "" &
dd truth "" "$T" &
dd truth-noadopt "" "$V" &
( [ -d /tmp/g5src/geant4-v11.3.2 ] || tar -xzf "$src/geant4.tar.gz" -C /tmp/g5src
  rm -rf /tmp/g5src/mem-geant4 /tmp/g5build/mem-geant4 /tmp/g5install/mem-geant4
  "$G5_REPO_DIR/stack/patch_source.sh" /tmp/g5src/geant4-v11.3.2 /tmp/g5src/mem-geant4 "$X" > "$res/patch_apply_geant4.log" 2>&1 \
      || { echo "build_geant4 rc=patch" > "$res/build_geant4.status"; exit 1; }
  t0=$(date +%s)
  inimage "$G5_REPO_DIR/stack/build_geant4.sh" /tmp/g5src/mem-geant4 /tmp/g5build/mem-geant4 /tmp/g5install/mem-geant4 > "$res/build_geant4.log" 2>&1
  echo "build_geant4 rc=$? wall_s=$(( $(date +%s) - t0 ))" > "$res/build_geant4.status"
  grep -q "rc=0" "$res/build_geant4.status" && dd all3 /tmp/g5install/mem-geant4 "$T" "$S" ) &
wait
cat "$res"/build_*.status; gzip -f "$res"/build_*.log
for t in control truth truth-noadopt geant4 all3; do
    grep -q "rc=0" "$res/build_$t.status" 2>/dev/null || { stamp "build $t failed"; exit 1; }
done

n="${G5_MEM_EVENTS:-128}"
stamp "four pools side by side, 4 x 8 x $n events each"
k=0
for t in control truth truth-noadopt all3; do
    cl="$(for c in $(seq 0 127); do [ $((c % 4)) = $k ] && printf "%s," "$c"; done)"; cl="${cl%,}"
    g4=""; [ "$t" = all3 ] && g4=/tmp/g5install/mem-geant4
    ( export G5_G4_PREFIX="$g4" G5_DD4HEP_PREFIX="/tmp/g5install/mem-dd4hep-$t"
      bench throughput --input "$G5_INPUT" --result "$res/mem_pool_$t.json" --out-dir "$scr/pool_$t" \
        --procs 4 --threads 8 --events-per-proc "$n" --same-events --seed 3001 --pin compact --core-list "$cl" \
        --label "memcheck pool $t" > "$res/mem_pool_$t.log" 2>&1 ) &
    k=$((k + 1))
done
wait
for t in control truth truth-noadopt all3; do grep -h "G5_LIBS" "$scr/pool_$t/w000/log.txt" | head -1 > "$res/libs_$t.txt"; done
python3 - "$res" "$n" > "$res/mem_summary.txt" <<'PY'
import json, sys
res, n = sys.argv[1], int(sys.argv[2])
bad = []
print("pool all_ok events peak_sum_worker_rss_gib worker_peak_rss_mib...")
for t in ("control", "truth", "truth-noadopt", "all3"):
    j = json.load(open("%s/mem_pool_%s.json" % (res, t)))
    p = j["pool"]
    w = sorted(x["peak_rss_mb"] for x in j["workers"])
    print(t, p["all_ok"], p["total_events"], p["peak_sum_worker_rss_gb"], " ".join("%.1f" % x for x in w))
    if not (p["all_ok"] is True and len(w) == 4 and p["total_events"] == 4 * n):
        bad.append(t)
if bad:
    print("memcheck incomplete: " + " ".join(bad))
    sys.exit(1)
PY
rc=$?; cat "$res/mem_summary.txt"
[ "$rc" = 0 ] || { stamp "memcheck incomplete"; exit 1; }
stamp "role memcheck done"
