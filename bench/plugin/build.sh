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
# had no profile. With -fprofile-use the build fails if any object has no profile file, if GCC reports an error, or if GCC warns that
# one of the hot functions below has no profile or a profile that does not match its code, unless G5_ALLOW_MISSING_PROFILE=1 (diagnostic builds only, never a timed plugin).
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
    lock="$G5_PLUGIN_SOURCE_COPY.lock"; mkdir -p /tmp/g5src
    # The copy is removed below, so neither it nor /tmp/g5src may be a link
    { [ ! -L /tmp/g5src ] && [ "$(cd -P /tmp/g5src && pwd -P)" = /tmp/g5src ] && [ ! -L "$G5_PLUGIN_SOURCE_COPY" ]; } \
        || { echo "/tmp/g5src and $G5_PLUGIN_SOURCE_COPY must not be links" >&2; exit 2; }
    waited=0   # one build at a time from the fixed path; give up after an hour, and at once if the lock cannot be made
    fails=0
    until mkdir "$lock" 2>/dev/null; do
        if [ -d "$lock" ]; then fails=0; else fails=$((fails + 1)); fi
        [ "$fails" -lt 3 ] || { echo "cannot make the lock $lock" >&2; exit 2; }
        [ "$waited" -lt 3600 ] || { echo "the lock $lock is still held after an hour; remove it if no build runs" >&2; exit 2; }
        sleep 5; waited=$((waited + 5))
    done
    trap 'rm -rf "$lock"' EXIT
    [ ! -L "$G5_PLUGIN_SOURCE_COPY" ] || { echo "$G5_PLUGIN_SOURCE_COPY must not be a link" >&2; exit 2; }
    rm -rf "$G5_PLUGIN_SOURCE_COPY"; mkdir -p "$G5_PLUGIN_SOURCE_COPY"; cp -a "$here"/. "$G5_PLUGIN_SOURCE_COPY"/
    src="$G5_PLUGIN_SOURCE_COPY"
    # The directory is emptied below, so only a dedicated one is accepted: /tmp/g5build/<name>-plugin, one level, no links.
    name="${G5_PLUGIN_BUILD_DIR#/tmp/g5build/}"
    [[ "$G5_PLUGIN_BUILD_DIR" == /tmp/g5build/* && "$name" =~ ^[A-Za-z0-9_.-]+-plugin$ && "$name" != .* ]] \
        || { echo "a build with a profile needs G5_PLUGIN_BUILD_DIR=/tmp/g5build/<name>-plugin, not $G5_PLUGIN_BUILD_DIR" >&2; exit 2; }
    [ ! -L /tmp/g5build ] && [ ! -L "$G5_PLUGIN_BUILD_DIR" ] || { echo "$G5_PLUGIN_BUILD_DIR must not be or lie under a link" >&2; exit 2; }
    if [ -d "$G5_PLUGIN_BUILD_DIR" ]; then
        (cd -P "$G5_PLUGIN_BUILD_DIR" && [ "$(pwd -P)" = "$G5_PLUGIN_BUILD_DIR" ] && find . ! -type d ! -name '*.gcda' -delete) \
            || { echo "cannot empty $G5_PLUGIN_BUILD_DIR" >&2; exit 2; }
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
    bad=0 rc=0   # grep: 0 found, 1 not found, anything else stops the build
    has() { rc=0; grep -qF "$@" || rc=$?; [ "$rc" -le 1 ] || { echo "PROFILE GUARD: cannot read the build log" >&2; exit 3; }; [ "$rc" = 0 ]; }
    if has "profile count data file not found" "$build/compile.log"; then echo "PROFILE GUARD: an object has no profile file" >&2; bad=1; fi
    if has "error: " "$build/compile.log"; then echo "PROFILE GUARD: the compiler reported an error" >&2; bad=1; fi
    # One pass over the log, with no file in between: every warning that a hot function has no profile or one that does not match its code
    flagged="$(printf '%s\n' "${hot[@]}" | awk 'NR == FNR { hot[n++] = "function '"'"'" $0; next }
        /not found in profile data|does not match its profile data/ { for (i = 0; i < n; i++) if (index($0, hot[i])) print "PROFILE GUARD: " $0 }' - "$build/compile.log")" \
        || { echo "PROFILE GUARD: cannot read the build log" >&2; exit 3; }
    if [ -n "$flagged" ]; then printf '%s\n' "$flagged" >&2; bad=1; fi
    if [ "$bad" = 1 ] && [ "${G5_ALLOW_MISSING_PROFILE:-}" != 1 ]; then
        echo "PROFILE GUARD: build stopped; train the profile from $G5_PLUGIN_SOURCE_COPY (bench/jobs/retrain_node.sh)" >&2
        exit 3
    fi
fi
mkdir -p "$dest"
cp -a "$build"/libGeant5Bench* "$dest/"
[ -n "${G5_PLUGIN_BUILD_DIR:-}" ] || rm -rf "$build"
ls -l "$dest"
