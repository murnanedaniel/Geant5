#!/usr/bin/env bash
# Build the benchmark plugin inside the image.
#   stack/run_in_image.sh bench/plugin/build.sh <install dir>
# The install dir receives libGeant5Bench.so and its .components file. Put it in
# G5_PLUGIN_PATH for later runs. G5_CXX_FLAGS, if set, replaces the compiler flags
# (bench/jobs/telemetry_role.sh builds it with frame pointers). G5_PLUGIN_BUILD_DIR, if set, is the build directory. It is
# kept, and G5_LD_FLAGS and G5_CMAKE_EXTRA apply too: a build that writes or reads a compiler profile
# (bench/jobs/retrain_profile_node.sh) needs the same directory twice, because GCC finds the profile by its path.
# With a compiler profile (-fprofile-generate or -fprofile-use in G5_CXX_FLAGS) the sources are first copied to one fixed path,
# G5_PLUGIN_SOURCE_COPY. GCC ties the profile of functions in an anonymous namespace to the path of their source, so a plugin built from
# another tree than the one that trained the profile loses it in its hottest functions (docs/benchmarks/step_parts.md, job 63066576:
# 2.5% slower, same output). With -fprofile-use the build then fails if one of the hot functions below has no profile, unless
# G5_ALLOW_MISSING_PROFILE=1 (diagnostic builds only; never for a timed or official plugin).
set -euo pipefail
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
src="$here"
case " ${G5_CXX_FLAGS:-} " in
*" -fprofile-generate"*|*" -fprofile-use"*)
    rm -rf "$G5_PLUGIN_SOURCE_COPY" && mkdir -p "$G5_PLUGIN_SOURCE_COPY" && cp -a "$here"/. "$G5_PLUGIN_SOURCE_COPY"/ && src="$G5_PLUGIN_SOURCE_COPY" ;;
esac
dest="${1:?usage: build.sh <install dir>}"
more=(); build="${G5_PLUGIN_BUILD_DIR:-}"
if [ -n "$build" ]; then
    mkdir -p "$build"; read -r -a more <<< "${G5_CMAKE_EXTRA:-}"
    more+=("-DCMAKE_SHARED_LINKER_FLAGS=${G5_LD_FLAGS:-}" "-DCMAKE_MODULE_LINKER_FLAGS=${G5_LD_FLAGS:-}" -DCMAKE_VERBOSE_MAKEFILE=ON)
else
    build="$(mktemp -d /tmp/g5bench-build.XXXXXX)"
fi
cmake -S "$src" -B "$build" -DCMAKE_BUILD_TYPE=Release ${G5_CXX_FLAGS:+"-DCMAKE_CXX_FLAGS=$G5_CXX_FLAGS"} ${more[@]+"${more[@]}"} >"$build/cmake.log" 2>&1 || { cat "$build/cmake.log"; exit 1; }
cmake --build "$build" -j 8 2>&1 | tee "$build/compile.log"
case " ${G5_CXX_FLAGS:-} " in
*" -fprofile-use"*)
    missing=0
    for f in "${hot[@]}"; do
        if grep -F "not found in profile data" "$build/compile.log" | grep -qF "function '$f"; then echo "PROFILE GUARD: no profile for $f" >&2; missing=1; fi
    done
    if [ "$missing" = 1 ] && [ "${G5_ALLOW_MISSING_PROFILE:-}" != 1 ]; then
        echo "PROFILE GUARD: hot functions were compiled without the profile; build the profile from $G5_PLUGIN_SOURCE_COPY (bench/jobs/retrain_node.sh)" >&2
        exit 3
    fi ;;
esac
mkdir -p "$dest"
cp -a "$build"/libGeant5Bench* "$dest/"
[ -n "${G5_PLUGIN_BUILD_DIR:-}" ] || rm -rf "$build"
ls -l "$dest"
