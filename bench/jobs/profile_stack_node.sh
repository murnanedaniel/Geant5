#!/usr/bin/env bash
# One node: where the CPU of the production stack goes (docs/benchmarks/next_targets.md).
#   profile_stack_node.sh <result dir>
# The build is the profile-guided one of the production stack, unchanged: perf copies a piece of the stack with every
# sample and unwinds it later from the unwind tables, so no frame pointers are needed. Three pools at 16 x 16, all with the
# options P_OPTIONS (default: the 25.5 ns limit, the slab walk and the null field):
#   cg     perf with call stacks
#   ctx    the same, with the step context log (particle and subdetector of every sample)
#   steps  step profile of the plugin: steps and time by subdetector, material, particle, process and energy
# P_CALLGRAPH: the call-graph mode of perf record, default dwarf,<P_DUMP>; fp for a build with frame pointers (docs/benchmarks/step_parts.md).
# G5_PROD_DIR: checkout with the three options; G5_PLUGIN_PATH: its plugin; G5_PROD_TAR: the build.
# Raw perf data stay in /tmp. Only counts per stack and the plugin files go to the result dir.
res="${1:?result dir}"; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
G5_REPO_DIR="${G5_PROD_DIR:?}"; source "$G5_PROD_DIR/bench/jobs/node_setup.sh"
procs="${P_PROCS:-16}"; thr="${P_THREADS:-16}"; ev="${P_EVENTS:-64}"; freq="${P_FREQ:-17}"; dump="${P_DUMP:-16384}"; par="${P_PAR:-64}"
scr="$(mktemp -d "$G5_SCRATCH/prof.XXXXXX")"; mkdir -p "$res" "$scr" /tmp/g5install
b="$(tar -tf "${G5_PROD_TAR:?}" | cut -d/ -f1 | sort -u | sed -n 's/-g4$//p')"; [ -n "$b" ] || { echo "no Geant4 in $G5_PROD_TAR"; exit 2; }
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
sum="$(sha256sum "${G5_PROD_TAR:?}" | cut -d' ' -f1)"   # a directory left by another tar file of the same name is replaced
[ "$(cat "/tmp/g5install/$b-g4/.tar_sha256" 2>/dev/null)" = "$sum" ] || { rm -rf "/tmp/g5install/$b-g4" "/tmp/g5install/$b-dd4hep"; tar -xf "$G5_PROD_TAR" -C /tmp/g5install && echo "$sum" > "/tmp/g5install/$b-g4/.tar_sha256" || exit 1; }
export G5_G4_PREFIX=/tmp/g5install/$b-g4 G5_DD4HEP_PREFIX=/tmp/g5install/$b-dd4hep
export G5_PRELOAD="$(ls $G5_G4_PREFIX/lib/libG4*.so | paste -sd:):$tbb"
# The size of the perf buffers is limited per user: take the largest that works.
cgmode="${P_CALLGRAPH:-dwarf,$dump}"
for mm in 256 128 64 32; do perf record -e cycles:u -F 17 --call-graph "$cgmode" -m $mm -o "$scr/try.data" -- true > "$scr/try.log" 2>&1 && break; mm=0; done
[ $mm != 0 ] || { cat "$scr/try.log"; stamp "perf does not work here"; exit 1; }
# The step log names threads by the ids the process sees: they must be those of the host, as in the perf data.
export G5_RUN_ARGS="--pid=host --network=host"
read -r -a arm <<< "${P_OPTIONS:---late-limit 25.5 --slab-walk both --null-field ECalBarrel,ECalEndcap,HCalBarrel,HCalEndcap,MuonSpectrometer}"
{ git -C "$G5_PROD_DIR" rev-parse HEAD; git -C "$here" rev-parse HEAD; sha256sum "$G5_PLUGIN_PATH"/*.so "${G5_PROD_TAR:-/dev/null}"; echo "procs=$procs threads=$thr events=$ev freq=$freq callgraph=$cgmode buffer_pages=$mm options=${arm[*]}"; perf version; } > "$res/code.txt"
pool() { # pool <tag> <events> <bench.py options>
    local tag="$1" n="$2"; shift 2; stamp "pool $tag: $procs x $thr x $n"
    "${rec[@]}" "$G5_PROD_DIR/stack/run_in_image.sh" python3 "$G5_PROD_DIR/bench/bench.py" throughput --input "$G5_INPUT" --result "$scr/$tag.json" \
        --out-dir "$scr/$tag" --procs "$procs" --threads "$thr" --events-per-proc "$n" --same-events --seed 3001 "${arm[@]}" "$@" > "$scr/$tag.log" 2>&1
    cp "$scr/$tag.json" "$res/pool_$tag.json"
    grep -h "G5_WINDOW\|G5_READOUT\|G5_SLAB_WALK [gn].*tracks\|G5_ELECTRON_MANAGER\|G5_ZERO_FIELD\|G5_CONSTANT_FIELD mode\|G5_NULLFIELD\|G5_ALLOCATOR\|G5_LIBS\|G5_DDSIM_DONE" "$scr/$tag"/w*/log.txt | cut -c1-300 > "$res/logs_$tag.txt"
    local ok; ok="$(grep -c "G5_DDSIM_DONE rc=0" "$res/logs_$tag.txt")"; stamp "pool $tag: $ok of $procs workers ended well"
    [ "$ok" = "$procs" ] || exit 1
}
folded() { # folded <tag> [tag log dir]: unwind in slices of time, in parallel
    local tag="$1" d="$scr/fold_$1" w; mkdir -p "$d"
    w="$(python3 - "$scr/$tag" "$par" <<'P'
import glob, json, sys
l = [json.load(open(p)) for p in glob.glob(sys.argv[1] + "/w*/bench.json")]
a, b, n = max(d["first_begin_monotonic_s"] for d in l), min(d["last_end_monotonic_s"] for d in l), int(sys.argv[2])
print(" ".join("%.6f,%.6f" % (a + (b - a) * i / n, a + (b - a) * (i + 1) / n - 1e-6) for i in range(n)))
P
)"
    [ -d "$scr/symfs" ] || inimage bash "$G5_PROD_DIR/bench/telemetry/make_symfs.sh" "$scr/maps.txt" "$scr/symfs"
    mkdir -p "$scr/symfs$G5_PLUGIN_PATH"; cp "$G5_PLUGIN_PATH"/*.so "$scr/symfs$G5_PLUGIN_PATH/"
    tail -4 "$scr/$tag.log" > "$res/perf_$tag.txt"   # states the samples lost, if any
    stamp "unwind $tag: $(stat -c %s "$scr/perf_$tag.data") bytes"; local i=0
    for s in $w; do
        ( perf script -f -i "$scr/perf_$tag.data" --symfs "$scr/symfs" --time "$s" --ns --no-inline -F tid,time,ip,sym,dso 2> "$d/err_$i.txt" |
          python3 "$here/bench/telemetry/fold_stacks.py" --plugin-json "$scr/$tag/w*/bench.json" ${2:+--tags "$2"} --out "$d/part_$i.tsv.gz" > "$d/part_$i.txt" ) &
        i=$((i + 1))
    done; wait
    [ "$(cat "$d"/part_*.txt | grep -c "^part")" = "$par" ] || { stamp "unwind $tag: a part is missing"; exit 1; }
    grep -h "^part" "$d"/part_*.txt > "$res/fold_$tag.txt"
    awk '/^thread/ {n[$2] += $3; c[$2] += $4} END {for (t in n) print t, n[t], c[t]}' "$d"/part_*.txt | sort -n > "$res/cut_by_thread_$tag.txt"
    sed 's/0x[0-9a-f]*/X/g; s/[0-9][0-9]*/N/g' "$d"/err_*.txt | sort | uniq -c | sort -rn | head -20 > "$res/unwind_messages_$tag.txt"
    python3 - "$d" "$res/stacks_$tag.tsv.gz" ${2:+tags} <<'P' || exit 1
import collections, glob, gzip, sys
c, head = collections.Counter(), []
for p in sorted(glob.glob(sys.argv[1] + "/part_*.tsv.gz")):
    for l in gzip.open(p, "rt"):
        if l[0] == "#": head.append(l); continue
        n, k = l.rstrip("\n").split("\t", 1); c[k] += int(n)
tot = [sum(int(h.split(w + "=")[1].split()[0]) for h in head) for w in ("read", "used", "cut", "joined")]
with gzip.open(sys.argv[2], "wt") as f:
    f.write("# parts=%d read=%d used=%d cut=%d joined=%d %s" % (len(head), *tot, head[0].split()[-2] + " " + head[0].split()[-1] + "\n"))
    for k, n in c.most_common(): f.write("%d\t%s\n" % (n, k))
print("samples in the window %d, without a root frame %d, joined to the step log %d, distinct stacks %d" % (tot[1], tot[2], tot[3], len(c)))
if len(sys.argv) > 3 and tot[3] < 0.9 * tot[1]: sys.exit("samples not joined to the step log")
P
    stamp "unwind $tag done"
}
rec=(perf record -e cycles:u -F "$freq" -k CLOCK_MONOTONIC --call-graph "$cgmode" -m "$mm" -o "$scr/perf_cg.data" --)
passes=" ${P_PASSES:-cg ctx steps} "
[[ $passes = *" cg "* ]] && { pool cg "$ev" --steering-arg=--dump-maps --steering-arg="$scr/maps.txt"
folded cg; }
rec=(perf record -e cycles:u -F "$freq" -k CLOCK_MONOTONIC --call-graph "$cgmode" -m "$mm" -o "$scr/perf_ctx.data" --)
[[ $passes = *" ctx "* ]] && { mkdir -p "$scr/tags"; pool ctx "$ev" --steering-arg=--dump-maps --steering-arg="$scr/maps.txt" --steering-arg=--tag-log --steering-arg="$scr/tags"
folded ctx "$scr/tags"; }
[[ $passes = *" steps "* ]] || { stamp "job done"; exit 0; }
rec=(env); pool steps "${P_STEP_EVENTS:-32}" --steering-arg=--profile-steps
mkdir -p "$res/plugin_steps"; for w in "$scr"/steps/w*/; do cp "$w/bench.json" "$res/plugin_steps/$(basename "$w").json"; done
ls -l "$res" | awk '{s += $5} END {printf "result files: %.1f MB\n", s / 1e6}'
stamp "job done"
