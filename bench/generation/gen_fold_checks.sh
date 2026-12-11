#!/usr/bin/env bash
# Signs by event type and multiplicity, and weight, jets, top pT and HT per merged event of one pack; run on the host.
#   gen_fold_checks.sh <pack dir> <result dir>       the parton events are dropped when both are complete
set -uo pipefail
pack="${1:?}"; out="${2:?}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; repo="$(cd "$here/../.." && pwd)"
mkdir -p "$out"; w="$(mktemp -d /tmp/g5checks_XXXXXX)"; trap 'rm -rf "$w"' EXIT
python3 "$here/gen_sh_merged.py" "$pack" > "$out/signs.txt" || exit 1
cat > "$w/obs.sh" <<'S'
set -uo pipefail
here="$1"; pack="$2"; out="$3"; w="$4"; cd "$w" || exit 2
sp=/spack/opt/spack/linux-x86_64; H=$(ls -d $sp/hepmc3-* | head -1); F=$(ls -d $sp/fastjet-* | head -1)
g++ -O2 -std=c++17 "$here/gen_observables.cc" -o obs -I"$H/include" -I"$F/include" -L"$H/lib" -L"$H/lib64" -Wl,-rpath,"$H/lib" -Wl,-rpath,"$H/lib64" -lHepMC3 \
    -L"$F/lib" -Wl,-rpath,"$F/lib" -lfastjet || exit 1
ls -d "$pack"/run_* | sed 's/.*run_//' | xargs -P "$5" -I{} sh -c 'zcat "$1/run_$2/events_0.hepmc.gz" | ./obs 2 2> /dev/null | gzip > "$3/obs_$2.txt.gz"' _ "$pack" {} "$out"
S
G5_G4DATA=/tmp G5_MOUNTS="$pack:$out:$w" "$repo/stack/run_in_image.sh" bash "$w/obs.sh" "$here" "$pack" "$out" "$w" "${G5_CHECK_JOBS:-16}" || exit 1
for r in "$pack"/run_*; do
    k="${r##*run_}"; want=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["events_out"])' "$r/run.json")
    got=$(zcat "$out/obs_$k.txt.gz" | grep -vc '^#'); [ "$got" = "$want" ] || { echo "run $k: $got of $want events"; exit 1; }
done
head -c 400 "$out/signs.txt"; rm -f "$pack"/run_*/events.lhe.gz
