#!/usr/bin/env bash
# One CPU node: the Geant4 pass without calorimeter e-, e+ and photons (docs/benchmarks/rest_of_geant4.md).
#   rest_node.sh <result dir>
# Build: the official one (R_TAR with its DD4hep, as in the drop pools of job 63025170), and the benchmark plugin of this
# checkout built with the stored profile of that build (R_PROFILE), so that the plugin has the em-stop fix of PR 128.
# Pools at R_PROCS x R_THREADS, every process the same R_EVENTS golden events, seed 3001, events handed out one at a time:
#   O     the official options with the drop (deep_*=0.3)
#   X     the same with --em-stop calo: calorimeter e-, e+ and photons are banked when made or when they enter, and not tracked
#   P     X again with R_PERF_EVENTS events under perf (cycles:u, no call stacks): self time by symbol in the event loop
#   C     the step profiler (bench.py costmap) with the options of X: time by subdetector, particle and process
# R_ORDER: the order of the passes (default "O X P C").
set -uo pipefail
res="${1:?result dir}"; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; mkdir -p "$res" "${G5_SCRATCH:?}"; res="$(cd "$res" && pwd)"
unset G5_PLUGIN_PATH G5_PRELOAD G5_STEERING_ARGS; export G5_REPO_DIR="$here"; source "$here/bench/jobs/node_setup.sh"
[ -z "${R_G4DATA:-}" ] || export G5_G4DATA="$R_G4DATA"
I="${R_INSTALL:-/tmp/g5install}" B="${R_BUILD:-/tmp/g5build}"; mkdir -p "$I" "$B"
scr="$(mktemp -d "${R_TMP:-/tmp}/g5rest.XXXXXX")"; trap 'rm -rf "${scr:?}"' EXIT
procs="${R_PROCS:-16}" thr="${R_THREADS:-16}" n="${R_EVENTS:-1024}" np="${R_PERF_EVENTS:-128}" freq="${R_FREQ:-199}"
stop() { stamp "STOPPED: $*"; exit 1; }
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
official=(--slab-walk both --steering-arg=--electron-manager --steering-arg=lean --steering-arg=--zero-field --steering-arg=on
          --late-limit 25.5 --readout-window 25 --steering-arg=--late-finish --steering-arg=hit
          --steering-arg=--constant-field --steering-arg=on --steering-arg=--ui "--steering-arg=/run/eventModulo~1"
          --steering-arg=--em-settings --steering-arg=deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3)
emstop=(--steering-arg=--em-stop --steering-arg=calo)
limits='G5_EM_DROP any_MeV=0,0,0,0 deep_MeV=0.3,0.3,0.3,0.3 factor=1 on=1'
{ git -C "$here" rev-parse HEAD; git -C "$here" status --short; hostname; echo "procs=$procs threads=$thr events=$n perf_events=$np freq=$freq"; perf version; } > "$res/code_$(hostname).txt"
sha256sum "${R_TAR:?}" "${R_PROFILE:?}" "$G5_INPUT" > "$res/inputs_$(hostname).sha256"

# --- build
b="$(tar -tf "$R_TAR" | cut -d/ -f1 | sort -u | sed -n 's/-g4$//p')"; [ -n "$b" ] || stop "no Geant4 in $R_TAR"
[ -d "$I/$b-g4" ] || tar -xf "$R_TAR" -C "$I" || stop "unpacking $R_TAR"
pre="$(ls "$I/$b-g4"/lib/libG4*.so | paste -sd:):$tbb"
rm -rf "${B:?}/$b-plugin" && tar -xf "$R_PROFILE" -C "$B" "$b-plugin" || stop "profile of the plugin"
common="-march=x86-64 -mtune=generic -fno-semantic-interposition -fvisibility-inlines-hidden -fno-plt"   # retrain_node.sh
( unset G5_G4_PREFIX G5_DD4HEP_PREFIX G5_PRELOAD G5_PLUGIN_PATH
  export G5_CXX_FLAGS="$common -fprofile-use -fprofile-correction -Wmissing-profile -Wno-error=coverage-mismatch" G5_LD_FLAGS="-Wl,-Bsymbolic-functions" \
         G5_CMAKE_EXTRA="-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON" G5_PLUGIN_BUILD_DIR="$B/$b-plugin"
  inimage "$here/bench/plugin/build.sh" "$scr/plugin" ) > "$res/build_plugin_$(hostname).log" 2>&1 || stop "plugin"
stamp "plugin built: $(grep -o "[^/ ]*\.gcda[^ ]* profile count data file not found" "$res/build_plugin_$(hostname).log" | sort -u | wc -l) objects without a profile, $(grep -c "coverage-mismatch\]" "$res/build_plugin_$(hostname).log") mismatch warnings"
sha256sum "$scr/plugin/libGeant5Bench.so" >> "$res/inputs_$(hostname).sha256"

checks() { # checks <tag> <em-stop yes|no>
    local t="$1" stopped="$2" w ok on
    (cd "$scr/$t" && grep -HE "G5_(WINDOW|READOUT|SLAB_WALK [gn].*tracks|ELECTRON_MANAGER|ZERO_FIELD|CONSTANT_FIELD|LIBS|DDSIM_DONE|EM_DROP|EM_SETTINGS|EM_BANK)" w*/log.txt) | cut -c1-400 > "$res/logs_$t.txt"
    w="$(ls -d "$scr/$t"/w*/ | wc -l)"
    ok="$(grep -c "G5_DDSIM_DONE rc=0" "$res/logs_$t.txt")"; [ "$ok" = "$w" ] || stop "$t: $ok of $w workers ended well"
    on="$(grep -cE "G5_EM_SETTINGS stopped_when_made=[1-9]" "$res/logs_$t.txt")"; [ "$on" = "$w" ] || stop "$t: the drop was on in $on of $w workers"
    [ "$(grep -cF "$limits" "$res/logs_$t.txt")" = "$w" ] || stop "$t: other drop limits"
    [ "$(grep -c "G5_LIBS geant4=$I/$b-g4/lib" "$res/logs_$t.txt")" = "$w" ] || stop "$t: other libraries"
    if [ "$stopped" = yes ]; then
        [ "$(grep -c "G5_EM_BANK resolved_regions=ECalBarrelRegion,ECalEndcapRegion,HCalBarrelRegion,HCalEndcapRegion,G5AbsorberECal,G5AbsorberHCal$" "$res/logs_$t.txt")" = "$w" ] || stop "$t: the bank did not resolve the six regions in every worker"
        ! grep -E "G5_EM_BANK regions=" "$res/logs_$t.txt" | grep -vqE "regions=6 .*found_inside=0 " || stop "$t: a bank summary with other regions or found_inside"
        # The summary is printed when the stacking action is destroyed, which threaded runs do not do at exit. Summaries
        # that are there must be right; found_inside is checked in the one-thread workers of pass C (em_stop_plates.py).
    else ! grep -q "G5_EM_BANK" "$res/logs_$t.txt" || stop "$t: the bank was on"; fi
    stamp "$t: checks passed in $w workers"
}
pool() { # pool <tag> <events per process> <em-stop yes|no> [prefix command...] :: [bench.py options]
    local t="$1" ev="$2" stopped="$3"; shift 3; local prefix=(); while [ "$1" != :: ]; do prefix+=("$1"); shift; done; shift
    local more=(); [ "$stopped" = yes ] && more=("${emstop[@]}")
    stamp "pool $t: $procs x $thr x $ev"
    ( export G5_G4_PREFIX="$I/$b-g4" G5_DD4HEP_PREFIX="$I/$b-dd4hep" G5_PLUGIN_PATH="$scr/plugin" G5_PRELOAD="$pre"
      "${prefix[@]}" "$here/stack/run_in_image.sh" python3 "$here/bench/bench.py" throughput --input "$G5_INPUT" --result "$res/pool_$t.json" --out-dir "$scr/$t" \
          --procs "$procs" --threads "$thr" --events-per-proc "$ev" --pin compact --same-events --seed 3001 "${official[@]}" "${more[@]}" "$@" --label "rest of geant4 $t" ) > "$res/pool_$t.log" 2>&1
    python3 -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["pool"]["all_ok"] is not True)' "$res/pool_$t.json" || { tail -qn 5 "$scr/$t"/w*/log.txt | head -30; stop "pool $t failed"; }
    checks "$t" "$stopped"
    mkdir -p "$res/workers_$t"; for d in "$scr/$t"/w*/; do cp "$d/bench.json" "$res/workers_$t/$(basename "$d").json"; done
    # R_DRY=1 (a test with a few events): batches of one event can't be told from the default there, so the check is left out
    [ -n "${R_DRY:-}" ] || python3 "${R_BATCHES:-$here/bench/gate/event_batches.py}" 1 "$res/workers_$t"/*.json > "$res/batches_$t.txt" 2>&1 || stop "pool $t: $(tail -1 "$res/batches_$t.txt")"
    stamp "$t $(python3 -c 'import json,sys
p=json.load(open(sys.argv[1]))["pool"]
print("node_ms=%.2f loop=%.2f cpu_s=%.4f rss_gb=%.1f" % (3.6e6/p["events_per_node_hour_outer"], p["node_ms_per_event_steady"], p["cpu_s_per_event_loop"], p["peak_sum_worker_rss_gb"]))' "$res/pool_$t.json")"
    rm -f "$scr/$t"/w*/edm4hep.root
}
perfpass() {
    local mm; for mm in 1024 512 256 128 64; do perf record -e cycles:u -F 17 -m $mm -o "$scr/try.data" -- true > "$scr/try.log" 2>&1 && break; mm=0; done
    [ "$mm" != 0 ] || { cat "$scr/try.log"; stop "perf does not work here"; }
    G5_RUN_ARGS="--pid=host --network=host" pool P "$np" yes perf record -e cycles:u -F "$freq" -k CLOCK_MONOTONIC -m "$mm" -o "$scr/perf.data" -- \
        :: --steering-arg=--dump-maps --steering-arg="$scr/maps.txt"
    local w; w="$(python3 - "$res/workers_P" <<'EOF'
import glob, json, sys
l = [json.load(open(p)) for p in glob.glob(sys.argv[1] + "/w*.json")]
print("%.6f,%.6f" % (max(d["first_begin_monotonic_s"] for d in l), min(d["last_end_monotonic_s"] for d in l)))
EOF
)" || stop "P: no event-loop window"
    cat "$scr"/maps.txt* 2>/dev/null | sort -u > "$scr/maps_all.txt"
    inimage bash "$here/bench/telemetry/make_symfs.sh" "$scr/maps_all.txt" "$scr/symfs" > "$res/symfs.txt" 2>&1 || stop "symfs"
    mkdir -p "$scr/symfs$scr/plugin"; cp "$scr/plugin"/*.so "$scr/symfs$scr/plugin/"
    perf report -i "$scr/perf.data" --symfs "$scr/symfs" --time "$w" --no-children --sort dso,sym -F overhead,sample,dso,sym --stdio -t $'\t' 2> "$res/perf_report_err.txt" \
        | grep -v '^#' | grep -v '^$' | gzip > "$res/perf_flat.tsv.gz" || stop "perf report"
    tail -3 "$res/pool_P.log" > "$res/perf_record_tail.txt"
    python3 "$here/bench/telemetry/rest_parts.py" "$res/perf_flat.tsv.gz" > "$res/perf_parts.txt" || stop "parts: $(tail -1 "$res/perf_parts.txt")"
    stamp "P: $(stat -c %s "$scr/perf.data") bytes, window $w; $(head -1 "$res/perf_parts.txt")"
    rm -f "$scr/perf.data"
}
costpass() {
    ( export G5_G4_PREFIX="$I/$b-g4" G5_DD4HEP_PREFIX="$I/$b-dd4hep" G5_PLUGIN_PATH="$scr/plugin" G5_PRELOAD="$pre"
      "$here/stack/run_in_image.sh" python3 "$here/bench/bench.py" costmap --result "$res/costmap.json" --out-dir "$scr/C" --procs "${R_COST_PROCS:-64}" \
          --events-per-proc "${R_COST_EVENTS:-4}" --input "$G5_INPUT" --seed 3001 "${official[@]}" "${emstop[@]}" --label "rest of geant4 costmap" ) > "$res/costmap.log" 2>&1 || stop "costmap: $(tail -3 "$res/costmap.log")"
    # the profiled workers: no calorimeter EM step, plates and bank as configured
    local k=0 f log; for f in $(grep -l '"step_profile": true' "$scr/C"/*/bench.json "$scr/C"/*/*/bench.json 2>/dev/null); do
        log="$(dirname "$f")/log.txt"
        python3 "$here/bench/gate/em_stop_plates.py" "$f" "$log" --plates yes > "$res/em_stop_check_$k.txt" 2>&1 || stop "costmap: em-stop check failed in $f: $(tail -1 "$res/em_stop_check_$k.txt")"
        k=$((k + 1)); [ $k -ge 4 ] && break
    done
    [ $k -gt 0 ] || stop "costmap: no profiled worker found"
    stamp "C: em-stop check passed in $k profiled workers; $(python3 "$here/bench/telemetry/rest_parts.py" --costmap "$res/costmap.json" | head -1)"
}

for p in ${R_ORDER:-O X P C}; do
    case "$p" in O) pool O "$n" no :: ;; X) pool X "$n" yes :: ;; P) perfpass ;; C) costpass ;; *) stop "unknown pass $p" ;; esac
done
stamp "done"
