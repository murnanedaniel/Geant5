#!/usr/bin/env bash
# Physics check of generated samples against Release 1, inside the pinned image.
#
#   stack/run_in_image.sh bash bench/generation/gen_physics.sh <work dir> <reference dir> <result json> <run dir>...
#
# <reference dir>: Release 1 HepMC3 files (*.hepmc.gz), r1_fxfx_xs.txt and r1_nmerged.txt (one value per
# Release 1 run, from the log of job 43808127). <run dir>: run_* directories of gen_run.sh. The FxFx
# cross-section that MadGraph prints scales with 1/(events requested); it is rescaled to 17,500 requested
# events, and the events after merging are compared as a fraction of the events requested.
set -uo pipefail
work="${1:?work dir}"
ref="${2:?reference dir}"
result="${3:?result json}"
shift 3
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
jobs="${G5_ANA_JOBS:-64}"
mkdir -p "$work/obs_ref" "$work/obs_new"
cd "$work" || exit 2
sp=/spack/opt/spack/linux-x86_64
H=$(ls -d $sp/hepmc3-* | head -1)
F=$(ls -d $sp/fastjet-* | head -1)
g++ -O2 -std=c++17 "$here/gen_observables.cc" -o gen_observables -I"$H/include" -I"$F/include" \
    -L"$H/lib" -L"$H/lib64" -Wl,-rpath,"$H/lib" -Wl,-rpath,"$H/lib64" -lHepMC3 \
    -L"$F/lib" -Wl,-rpath,"$F/lib" -lfastjet || exit 1
ls "$ref"/*.hepmc.gz | xargs -P "$jobs" -I{} sh -c 'f={}; o=obs_ref/$(basename $f .hepmc.gz).txt; [ -s $o ] || zcat $f | ./gen_observables 2>/dev/null > $o'
: > new_xs.txt
: > new_survival.txt
for d in "$@"; do
    for r in "$d"/run_*/run.json; do
        python3 - "$r" >> new_xs.txt <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))
if r["rc"] == 0 and r["events_out"] > 0 and len(r["fxfx_xs_pb_as_printed"]) == 1:
    print(r["fxfx_xs_pb_as_printed"][0] * r["events_requested"] / 17500.0)
PY
        python3 -c "import json,sys; r=json.load(open(sys.argv[1])); print(r['events_out']/r['events_requested']) if r['rc']==0 and r['events_out']>0 else None" "$r" >> new_survival.txt
    done
    for f in "$d"/run_*/events_*.hepmc.gz; do
        echo "$f"
    done
done | xargs -P "$jobs" -I{} sh -c 'f={}; o=obs_new/$(echo $f | md5sum | cut -c1-12).txt; [ -s $o ] || zcat $f | ./gen_observables 2 2>/dev/null > $o'
sed -i '/^None$/d' new_survival.txt
awk '{print $1 / 17500}' "$ref/r1_nmerged.txt" > ref_survival.txt
python3 "$here/gen_compare.py" --ref obs_ref/*.txt --new obs_new/*.txt --ref-xs "$ref/r1_fxfx_xs.txt" \
    --new-xs new_xs.txt --ref-survival ref_survival.txt --new-survival new_survival.txt --result "$result"
