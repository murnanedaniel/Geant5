#!/usr/bin/env bash
# Build the benchmark plugin inside the image.
#   stack/run_in_image.sh bench/plugin/build.sh <install dir>
# The install dir receives libGeant5Bench.so and its .components file. Put it in
# G5_PLUGIN_PATH for later runs. G5_CXX_FLAGS, if set, replaces the compiler flags
# (bench/jobs/telemetry_role.sh builds it with frame pointers). G5_PLUGIN_BUILD_DIR, if set, is the build directory. It is
# kept, and G5_LD_FLAGS and G5_CMAKE_EXTRA apply too: a build that writes or reads a compiler profile
# (bench/jobs/retrain_profile_node.sh) needs the same directory twice, because GCC finds the profile by its path.
# With a compiler profile (-fprofile-generate or -fprofile-use in G5_CXX_FLAGS) the sources are first copied to one fixed path,
# G5_PLUGIN_SOURCE_COPY, under a lock held to the end of the build. A plugin built with the stored profile from another tree than the one that
# trained it ran 2.5% slower with the same output (job 63066576), and GCC printed that its hottest functions, all in anonymous namespaces,
# had no profile. With -fprofile-use the build fails if any object has no profile file, or if one of the hot functions below has no profile
# or a profile that does not match its code, unless G5_ALLOW_MISSING_PROFILE=1 (diagnostic builds only, never a timed plugin).
# A build with a profile starts from a build directory that holds nothing but profile files, so that every object is compiled again.
# A build killed with SIGKILL leaves the lock directory behind; remove it by hand.
set -euo pipefail
export LC_ALL=C   # GCC quotes names with a plain ' in this locale
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
G5_PLUGIN_SOURCE_COPY=/tmp/g5src/geant5-plugin
# The functions of the plugin with most of the samples of a profile of the official configuration (job 63035880), as GCC names them
hot=("(anonymous namespace)::G5ElectronManager::HandOverOneTrack(G4Track*)"
     "(anonymous namespace)::G5ElectronManager::make<false, false, false>("
     "(anonymous namespace)::G5ElectronManager::act("
     "(anonymous namespace)::G5SlabWalkManager::HandOverOneTrack(G4Track*)"
     "(anonymous namespace)::G5SlabWalkManager::walk("
     "(anonymous namespace)::ZeroDriver::AdvanceChordLimited("
     "(anonymous namespace)::accurateLoop("
     "(anonymous namespace)::constantChord("
     "(anonymous namespace)::Rk4::rhs("
     "dd4hep::sim::G5WindowStepAction::operator()("
     "dd4hep::sim::G5EmSettingsStackAction::classifyNewTrack(")
dest="${1:?usage: build.sh <install dir>}"
src="$here" profile=no
case " ${G5_CXX_FLAGS:-} " in *" -fprofile-generate"*) profile=gen ;; *" -fprofile-use"*) profile=use ;; esac
if [ "$profile" != no ]; then
    [ -n "${G5_PLUGIN_BUILD_DIR:-}" ] || { echo "a build with a profile needs G5_PLUGIN_BUILD_DIR" >&2; exit 2; }
    lock="$G5_PLUGIN_SOURCE_COPY.lock"; mkdir -p "$(dirname "$G5_PLUGIN_SOURCE_COPY")"
    until mkdir "$lock" 2>/dev/null; do sleep 5; done   # one build at a time from the fixed path
    trap 'rm -rf "$lock"' EXIT
    rm -rf "$G5_PLUGIN_SOURCE_COPY"; mkdir -p "$G5_PLUGIN_SOURCE_COPY"; cp -a "$here"/. "$G5_PLUGIN_SOURCE_COPY"/
    src="$G5_PLUGIN_SOURCE_COPY"
    if [ -d "$G5_PLUGIN_BUILD_DIR" ]; then
        (cd "$G5_PLUGIN_BUILD_DIR" && find . ! -type d ! -name '*.gcda' -delete)
    fi
fi
more=(); build="${G5_PLUGIN_BUILD_DIR:-}"
if [ -n "$build" ]; then
    mkdir -p "$build"; read -r -a more <<< "${G5_CMAKE_EXTRA:-}"
    more+=("-DCMAKE_SHARED_LINKER_FLAGS=${G5_LD_FLAGS:-}" "-DCMAKE_MODULE_LINKER_FLAGS=${G5_LD_FLAGS:-}" -DCMAKE_VERBOSE_MAKEFILE=ON)
else
    build="$(mktemp -d /tmp/g5bench-build.XXXXXX)"
fi
cmake -S "$src" -B "$build" -DCMAKE_BUILD_TYPE=Release ${G5_CXX_FLAGS:+"-DCMAKE_CXX_FLAGS=$G5_CXX_FLAGS"} ${more[@]+"${more[@]}"} >"$build/cmake.log" 2>&1 || { cat "$build/cmake.log"; exit 1; }
cmake --build "$build" -j 8 2>&1 | tee "$build/compile.log"
if [ "$profile" = use ]; then
    bad=0
    if grep -q "profile count data file not found" "$build/compile.log"; then echo "PROFILE GUARD: an object has no profile file" >&2; bad=1; fi
    grep -F -e "not found in profile data" -e "does not match its profile data" -e "corrupted profile info" "$build/compile.log" > "$build/profile_warnings.txt" || true
    for f in "${hot[@]}"; do
        if grep -qF "function '$f" "$build/profile_warnings.txt"; then echo "PROFILE GUARD: no usable profile for $f" >&2; bad=1; fi
    done
    if [ "$bad" = 1 ] && [ "${G5_ALLOW_MISSING_PROFILE:-}" != 1 ]; then
        echo "PROFILE GUARD: build stopped; train the profile from $G5_PLUGIN_SOURCE_COPY (bench/jobs/retrain_node.sh)" >&2
        exit 3
    fi
fi
mkdir -p "$dest"
cp -a "$build"/libGeant5Bench* "$dest/"
[ -n "${G5_PLUGIN_BUILD_DIR:-}" ] || rm -rf "$build"
ls -l "$dest"
