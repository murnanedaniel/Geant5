#!/usr/bin/env bash
# Observables of every finished run of one or more packs while the packs are still running, inside the image; the HepMC file of a run is
# dropped when its results are complete, so that the disk use stays small. The parton events are kept.
#   gen_version_post.sh <result dir> <stop file> <parallel> <pack dir> ...
# Results: <result dir>/<pack>/obs_<k>.txt.gz (gen_jet_observables.cc) and signs_<k>.json (gen_sh_merged.py). Ends when the stop file exists
# and no run is left. A run with an error keeps its files and is listed in <result dir>/<pack>/failed.txt.
set -uo pipefail
res="$1"; stop="$2"; par="$3"; shift 3
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
sp=/spack/opt/spack/linux-x86_64; H=$(ls -d $sp/hepmc3-* | head -1); F=$(ls -d $sp/fastjet-* | head -1)
w="$(mktemp -d)"; trap 'rm -rf "$w"' EXIT
g++ -O2 -std=c++17 "$here/gen_jet_observables.cc" -o "$w/obs" -I"$H/include" -I"$F/include" -L"$H/lib" -L"$H/lib64" -Wl,-rpath,"$H/lib" -Wl,-rpath,"$H/lib64" \
    -lHepMC3 -L"$F/lib" -Wl,-rpath,"$F/lib" -lfastjet || exit 1
export here w G5_CHECK_JOBS=1
one() {   # <pack dir> <k> <result dir of the pack>
    local r="$1/run_$2" k="$2" o="$3" want got
    want=$(python3 -c 'import json,sys; r = json.load(open(sys.argv[1])); print(r["events_out"] if r["rc"] == 0 else 0)' "$r/run.json") || want=0
    if [ "$want" -gt 0 ] \
        && zcat "$r"/events_0.hepmc.gz | "$w/obs" 2> /dev/null | grep -v '^#' | gzip > "$o/part_$k.txt.gz" \
        && got=$(zcat "$o/part_$k.txt.gz" | wc -l) && [ "$got" = "$want" ] \
        && python3 "$here/gen_sh_merged.py" "$1" "$k" > "$o/signs_$k.txt" \
        && cp "$r/run.json" "$o/run_$k.json" && mv "$o/part_$k.txt.gz" "$o/obs_$k.txt.gz"
    then rm -f "$r/events_0.hepmc.gz"; touch "$r/POST_DONE"
    else echo "run $k: $want events wanted, ${got:-none} in the result" >> "$o/failed.txt"; touch "$r/POST_FAILED"; fi
}
export -f one
while true; do
    last=0; [ -e "$stop" ] && last=1
    for p in "$@"; do
        o="$res/$(basename "$p")"; mkdir -p "$o"
        for j in "$p"/run_*/run.json; do
            [ -s "$j" ] || continue
            r="${j%/run.json}"; { [ -e "$r/POST_DONE" ] || [ -e "$r/POST_FAILED" ]; } || echo "$p ${r##*/run_} $o"
        done
    done > "$w/todo"
    if [ -s "$w/todo" ]; then xargs -P "$par" -L 1 bash -c 'one "$@"' _ < "$w/todo"; elif [ "$last" = 1 ]; then break; else sleep 20; fi
done
