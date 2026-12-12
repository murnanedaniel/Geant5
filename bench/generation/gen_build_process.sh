#!/usr/bin/env bash
# Build of the golden process (FxFx ttbar + 0,1,2 jets at NLO) inside the pinned image, with the loop
# reduction libraries of the image linked in (output_dependencies = external: Ninja, COLLIER). The image
# default is `internal`, which leaves them out (docs/benchmarks/generation_packed.md).
#
#   gen_build_process.sh output <work dir> <tarball with the cards to copy>
#   gen_build_process.sh grids  <work dir> <result tarball>
#   gen_build_process.sh libs   <work dir> -      (repair of lib/ of a process written before fix_libs)
#
# output: writes the process with MadGraph, copies the cards of an existing build (so that the two builds
#         differ in nothing but the libraries), adds -mcmodel=medium as the production stage does, and
#         compiles. About an hour and a half; uses the cores of the node for the compilation.
# grids:  the grid and envelope run of the production stage, `bin/generate_events -f --name run_build`
#         with nevents = 0. Two steps; the second ends with four channel jobs of about eight hours each
#         on one core, so this stage does not fit a 4 h job. Then the process is packed.
# Both stages write a time-stamped log and a line per phase to <work dir>/timeline.txt. The work directory
# should be on a file system that survives the job, so that a stage that runs out of time leaves its state.
set -uo pipefail
stage="${1:?output|grids}"
work="${2:?work dir}"
arg="${3:?cards tarball (output) or result tarball (grids)}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
sp=/spack/opt/spack/linux-x86_64
# G5_MG_DIR: another MadGraph than the one of the image (unpacked release, writable, with input/mg5_configuration.txt from
# gen_mg_setup.sh). The compilers and libraries stay those of the image.
mg="${G5_MG_DIR:-$(ls -d $sp/madgraph5amc-* | head -1)}"
[ -x "$mg/bin/mg5_aMC" ] || { echo "no MadGraph in $mg" >&2; exit 2; }
mkdir -p "$work" && cd "$work" || exit 2
export HOME="$work"
mark() { echo "$(date +%s) $(date +%FT%T) $*" | tee -a "$work/timeline.txt"; }
stamp() { while IFS= read -r line; do echo "$(date +%s.%N) $line"; done; }

# With output_dependencies = external the process links CutTools and IREGI in the MadGraph installation.
# The image has no compiled IREGI: MadGraph compiles it on first use into the container's own layer, which
# is gone when the container exits. So the libraries are copied into the process (lib/), and IREGI is
# compiled in the work directory when the installation has none.
fix_libs() {
    local l t
    for l in madgraph_process/lib/*; do
        [ -L "$l" ] || continue
        t="$(readlink "$l")"
        if [ ! -e "$t" ] && [ "$(basename "$l")" = libiregi.a ]; then
            rm -rf IREGI_build && cp -r "$mg/vendor/IREGI" IREGI_build && chmod -R u+w IREGI_build
            ( cd IREGI_build/src && make clean -f makefile_ML5_lib; make -f makefile_ML5_lib ) > iregi_build.log 2>&1   # serial: Fortran modules
            t="$work/IREGI_build/src/libiregi.a"
            mark "IREGI compiled in the work directory"
        fi
        [ -e "$t" ] || { mark "library $l has no target $t"; return 1; }
        rm "$l" && cp "$t" "$l" || return 1
    done
    mark "libraries in lib/: $(ls madgraph_process/lib | tr '\n' ' ')"
}

case "$stage" in
libs)
    [ -d madgraph_process/lib ] || { echo "no process in $work" >&2; exit 2; }
    fix_libs || exit 1
    ;;
output)
    rm -rf madgraph_process cards_src
    cat > proc.mg5 <<EOF
set auto_update 0
set output_dependencies external
set fortran_compiler gfortran -mcmodel=medium
import model sm-no_b_mass
define p = g u c d s u~ c~ d~ s~
define j = g u c d s u~ c~ d~ s~
define l+ = e+ mu+
define l- = e- mu-
define vl = ve vm vt
define vl~ = ve~ vm~ vt~
define p = 21 2 4 1 3 -2 -4 -1 -3 5 -5 # pass to 5 flavors
define j = p
import model loop_sm-no_b_mass
generate p p > t t~ [QCD]
add process p p > t t~ j [QCD]
add process p p > t t~ j j [QCD]
output madgraph_process -f
exit
EOF
    # G5_TEST_SMALL=1: only p p > t t~, for a test of the scripts.
    [ "${G5_TEST_SMALL:-0}" = 1 ] && sed -i '/^add process/d' proc.mg5
    mark "output start (MadGraph $mg)"
    "$mg/bin/mg5_aMC" proc.mg5 2>&1 | stamp > mg_output.log
    mark "output end rc=${PIPESTATUS[0]}"
    [ -x madgraph_process/bin/generate_events ] || { mark "no process written"; exit 1; }
    grep -n "^libcuttools" madgraph_process/Source/make_opts | tee -a timeline.txt
    grep -q -- "-lninja" madgraph_process/Source/make_opts || { mark "Ninja is not on the link line"; exit 1; }
    # Cards of the existing build: run, shower, parameters, FKS and MadLoop settings.
    mkdir cards_src
    tar -xzf "$arg" -C cards_src --no-same-owner --wildcards '*/Cards/run_card.dat' '*/Cards/shower_card.dat' '*/Cards/param_card.dat' \
        '*/Cards/FKS_params.dat' '*/Cards/MadLoopParams.dat' || { mark "cards not extracted"; exit 1; }
    for c in run_card.dat shower_card.dat param_card.dat FKS_params.dat MadLoopParams.dat; do
        cp cards_src/*/Cards/$c madgraph_process/Cards/$c && cmp cards_src/*/Cards/$c madgraph_process/Cards/$c \
            || { mark "card $c not copied"; exit 1; }
    done
    fix_libs || exit 1
    # As the production stage: -mcmodel=medium after -fno-automatic in make_opts, if not there.
    grep -q -- "-mcmodel=medium" madgraph_process/Source/make_opts || \
        sed -i 's/^FFLAGS+= -fno-automatic$/&\nFFLAGS+= -mcmodel=medium/' madgraph_process/Source/make_opts
    grep -n "mcmodel" madgraph_process/Source/make_opts | tee -a timeline.txt
    # Optional: compiler flags in place of -O, copied Born evaluations, and weights by points in the second grid step.
    if [ -n "${G5_GEN_FLAGS:-}" ]; then
        sed -i -E "s|^FFLAGS = -O$|FFLAGS = $G5_GEN_FLAGS|; s|^CXXFLAGS = -O |CXXFLAGS = $G5_GEN_FLAGS |; s|^CFLAGS = -O |CFLAGS = $G5_GEN_FLAGS |" madgraph_process/Source/make_opts
        grep -q "^FFLAGS = $G5_GEN_FLAGS\$" madgraph_process/Source/make_opts || { mark "FFLAGS not set"; exit 1; }
        mark "FFLAGS = $G5_GEN_FLAGS"
    fi
    if [ "${G5_BORN_CACHE:-0}" = 1 ]; then python3 "$here/gen_born_cache.py" madgraph_process || { mark "Born cache not applied"; exit 1; }; mark "Born cache applied"; fi
    if [ "${G5_POINT_WEIGHTS:-0}" = 1 ]; then python3 "$here/gen_point_weights.py" madgraph_process || { mark "point weights not applied"; exit 1; }; mark "point weights applied"; fi
    # Optional accuracy of the second grid step, and the number of cores of the grid run.
    if [ -n "${G5_REQ_ACC:-}" ]; then
        sed -i -E "s/^ *\S+ = req_acc /$G5_REQ_ACC = req_acc /" madgraph_process/Cards/run_card.dat
        grep -q "^$G5_REQ_ACC = req_acc " madgraph_process/Cards/run_card.dat || { mark "req_acc not set"; exit 1; }
    fi
    if [ -n "${G5_NB_CORE:-}" ]; then
        sed -i -E '/^\s*#?\s*(run_mode|nb_core)\s*=/d' madgraph_process/Cards/amcatnlo_configuration.txt
        printf 'run_mode = 2\nnb_core = %s\n' "$G5_NB_CORE" >> madgraph_process/Cards/amcatnlo_configuration.txt
    fi
    mark "compile start"
    ( cd madgraph_process && ./bin/aMCatNLO compile MC -f ) 2>&1 | stamp > mg_compile.log
    mark "compile end rc=${PIPESTATUS[0]}"
    n=$(ls madgraph_process/SubProcesses/P*/madevent_mintMC 2>/dev/null | wc -l)
    d=$(ls -d madgraph_process/SubProcesses/P*/ | wc -l)
    mark "executables $n of $d subprocess directories"
    [ "$n" = "$d" ] || exit 1
    ;;
grids)
    [ -x madgraph_process/bin/generate_events ] || { echo "no process in $work" >&2; exit 2; }
    rm -f madgraph_process/Events/run_build/summary.txt   # a summary of an earlier attempt must not pass the check
    mark "grids start"
    ( cd madgraph_process && ./bin/generate_events -f --name run_build ) 2>&1 | stamp > mg_grids.log
    rc=${PIPESTATUS[0]}
    mark "grids end rc=$rc"
    n=$(ls madgraph_process/SubProcesses/P*/GF*/mint_grids 2>/dev/null | wc -l)
    mark "channels with grids: $n"
    [ "$rc" = 0 ] || exit 1
    grep -q "Total cross section" madgraph_process/Events/run_build/summary.txt 2>/dev/null || { mark "no summary"; exit 1; }
    mark "pack start"
    { tar -czf "$arg.part" madgraph_process && mv "$arg.part" "$arg"; } || { mark "pack failed"; exit 1; }
    mark "pack end $(stat -c %s "$arg") bytes"
    ;;
flags)
    # A copy of a finished process (grids included) recompiled with other compiler flags:
    #   gen_build_process.sh flags <work dir of the finished build> <result tarball> "<FFLAGS>" [<CXXFLAGS>]
    # The copy goes to <work dir>_<tarball name>. The flags replace "-O" of FFLAGS (and of CXXFLAGS and CFLAGS)
    # in Source/make_opts; the libraries compiled outside the process (CutTools, IREGI, Ninja, COLLIER, LHAPDF,
    # Pythia) are not rebuilt.
    ff="${4:?FFLAGS}"; cf="${5:-$ff}"
    dst="${work}_$(basename "$arg" .tgz)"
    rm -rf "$dst" && mkdir -p "$dst" && cp -a "$work/madgraph_process" "$dst/" || exit 1
    cd "$dst" && work="$dst"
    mark "flags copy of $(dirname "$dst")/build: FFLAGS=$ff CXXFLAGS=$cf"
    sed -i -E "s|^FFLAGS = -O$|FFLAGS = $ff|; s|^CXXFLAGS = -O |CXXFLAGS = $cf |; s|^CFLAGS = -O |CFLAGS = $cf |" madgraph_process/Source/make_opts
    grep -nE "^(FFLAGS|CXXFLAGS|CFLAGS) ?=" madgraph_process/Source/make_opts | tee -a timeline.txt
    grep -q "^FFLAGS = $ff\$" madgraph_process/Source/make_opts || { mark "FFLAGS not set"; exit 1; }
    # G5_NOSTRIP=1 keeps the symbols of the event generation executable, for a profile by function.
    if [ "${G5_NOSTRIP:-0}" = 1 ]; then
        sed -i 's/^\tstrip madevent_mintMC$/\ttrue/' madgraph_process/SubProcesses/makefile_fks_dir
        mark "strip of madevent_mintMC removed"
    fi
    # G5_BORN_CACHE=1 applies gen_born_cache.py (repeated Born evaluations are copied) before the compilation.
    if [ "${G5_BORN_CACHE:-0}" = 1 ]; then
        python3 "$here/gen_born_cache.py" madgraph_process || { mark "Born cache not applied"; exit 1; }
        mark "Born cache applied, MadGraph $(grep -o '"madgraph": "[^"]*"' madgraph_process/born_cache.json)"
    fi
    n0=$(ls madgraph_process/SubProcesses/P*/GF*/mint_grids | wc -l)
    # make does not rebuild an object when only the flags change: remove what was compiled in the process. The
    # two copied loop libraries stay.
    find madgraph_process -type f \( -name '*.o' -o -name '*.a' -o -name madevent_mintMC \) \
        ! -name libcts.a ! -name libiregi.a -delete
    nd=$(wc -w < madgraph_process/SubProcesses/subproc.mg)
    mark "compile start"
    ( cd madgraph_process && ./bin/aMCatNLO compile MC -f ) 2>&1 | stamp > mg_compile.log
    mark "compile end rc=${PIPESTATUS[0]}"
    n=$(ls madgraph_process/SubProcesses/P*/madevent_mintMC 2>/dev/null | wc -l)
    n1=$(ls madgraph_process/SubProcesses/P*/GF*/mint_grids | wc -l)
    mark "executables $n, channels with grids $n1 (before $n0)"
    [ "$n" = "$nd" ] && [ "$n1" = "$n0" ] || exit 1
    { tar -czf "$arg.part" madgraph_process && mv "$arg.part" "$arg"; } || { mark "pack failed"; exit 1; }
    mark "pack end $(stat -c %s "$arg") bytes"
    ;;
*) echo "unknown stage $stage" >&2; exit 2 ;;
esac
