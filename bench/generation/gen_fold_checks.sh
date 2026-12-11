#!/usr/bin/env bash
# Signs by event type and multiplicity, and weight, jets, top pT and HT per merged event of one pack; run on the host.
#   gen_fold_checks.sh <pack dir> <result dir>
# Only runs that ended well are read. The parton events of these runs are dropped when both results are complete; a failed run keeps its files.
set -uo pipefail
pack="${1:?}"; out="${2:?}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; repo="$(cd "$here/../.." && pwd)"
mkdir -p "$out"; w="$(mktemp -d /tmp/g5checks_XXXXXX)"; trap 'rm -rf "$w"' EXIT
good="$(python3 -c 'import glob, json, sys
for f in sorted(glob.glob(sys.argv[1] + "/run_*/run.json")):
    r = json.load(open(f))
    if r["rc"] == 0 and r["events_out"] > 0: print(f.split("/")[-2][4:])' "$pack")"
[ -n "$good" ] || { echo "no good run in $pack"; exit 1; }
python3 "$here/gen_sh_merged.py" "$pack" $good > "$w/signs.txt" && mv "$w/signs.txt" "$out/signs.txt" || exit 1
cat > "$w/obs.sh" <<'S'
set -uo pipefail
here="$1"; pack="$2"; out="$3"; w="$4"; cd "$w" || exit 2
sp=/spack/opt/spack/linux-x86_64; H=$(ls -d $sp/hepmc3-* | head -1); F=$(ls -d $sp/fastjet-* | head -1)
g++ -O2 -std=c++17 "$here/gen_observables.cc" -o obs -I"$H/include" -I"$F/include" -L"$H/lib" -L"$H/lib64" -Wl,-rpath,"$H/lib" -Wl,-rpath,"$H/lib64" -lHepMC3 \
    -L"$F/lib" -Wl,-rpath,"$F/lib" -lfastjet || exit 1
printf '%s\n' $6 | xargs -P "$5" -I{} bash -c 'set -o pipefail; zcat "$1/run_$2/events_0.hepmc.gz" | ./obs 2 2> /dev/null | gzip > "$3/part_$2.txt.gz"' _ "$pack" {} "$out"
S
G5_G4DATA=/tmp G5_MOUNTS="$pack:$out:$w" "$repo/stack/run_in_image.sh" bash "$w/obs.sh" "$here" "$pack" "$out" "$w" "${G5_CHECK_JOBS:-16}" "$good" || exit 1
for k in $good; do
    r="$pack/run_$k"; want=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["events_out"])' "$r/run.json") || exit 1
    # pipefail: a damaged file fails here even when the count is the expected one
    got=$(zcat "$out/part_$k.txt.gz" | grep -vc '^#') && [ -n "$want" ] && [ "$got" = "$want" ] || { echo "run $k: $got of $want events, or the file is damaged"; exit 1; }
    mv "$out/part_$k.txt.gz" "$out/obs_$k.txt.gz" && [ -s "$out/obs_$k.txt.gz" ] || { echo "run $k: result not saved"; exit 1; }
done
head -c 400 "$out/signs.txt" || exit 1
for k in $good; do rm -f "$pack/run_$k/events.lhe.gz"; done
