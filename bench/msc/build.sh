#!/usr/bin/env bash
# Build the SampleScattering capture library and the replay inside the image (docs/benchmarks/simd_events.md).
#   stack/run_in_image.sh bench/msc/build.sh <install dir> <build dir>
# Against G5_G4_PREFIX and G5_DD4HEP_PREFIX. The replay header comes from the Geant4 patch of the screen, applied to an empty directory.
# The install dir receives libGeant5MscCapture.so, its .components file, g5_msc_replay and the flags of each object.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
dest="${1:?install dir}"; build="${2:?build dir}"
mkdir -p "$build" "$dest"
patchfile="$here/../../stack/patches/geant4/screen/urban-msc-lanes.patch"
if [ ! -f "$patchfile" ]; then
    echo "The lane patch, the job script and --msc-capture are kept in tag stop/simd-events (docs/benchmarks/simd_events.md). Build from that tag." >&2
    exit 2
fi
lanes="$build/lanes-src"; rm -rf "$lanes"; mkdir -p "$lanes"
patch -s -p1 -d "$lanes" < "$patchfile"
inc="$lanes/source/processes/electromagnetic/standard/include"
cmake -S "$here" -B "$build" -DCMAKE_BUILD_TYPE=Release -DLANES_INCLUDE="$inc" >"$build/cmake.log" 2>&1 || { cat "$build/cmake.log"; exit 1; }
cmake --build "$build" -j 16 -- VERBOSE=1 > "$build/make.log" 2>&1 || { grep -B2 -A20 "error" "$build/make.log" | head -80; exit 1; }
grep -E "(scalar|lanes|replay|Geant5MscCapture)\.cpp\.o -c" "$build/make.log" > "$dest/compile_lines.txt" || true
cp -a "$build"/libGeant5MscCapture* "$build"/g5_msc_replay "$dest/"
ls -l "$dest"
