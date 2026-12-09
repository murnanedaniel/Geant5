# Environment inside the pinned image. Source it; do not execute it.
#
# The image installs everything with Spack under /spack and ships ODD under /opt/odd.
# Optional overrides, all host paths that must be mounted in the container:
#   G5_G4_PREFIX      install prefix of a from-source Geant4 (stack/build_geant4.sh)
#   G5_DD4HEP_PREFIX  install prefix of a from-source DD4hep (stack/build_dd4hep.sh)
#   G5_PLUGIN_PATH    colon-separated directories with extra DD4hep plugin libraries
#   G5_PYDEPS         directory with extra Python packages (pip --target), analysis only
#   G5_PRELOAD        a library to preload (must be under a mounted path)
#   G5_RUN_ENV        VAR=value settings for the run, separated by spaces

_g5_spack=/spack/opt/spack/linux-x86_64
if [ ! -d "$_g5_spack" ]; then
    echo "stack/env.sh: not inside the software image ($_g5_spack is missing)" >&2
    return 1 2>/dev/null || exit 1
fi

# PATH and CMAKE_PREFIX_PATH come from the image's own .bashrc, which only runs for
# interactive shells. Pretend to be one, and silence its banner.
[ -z "${PS1:-}" ] && export PS1="g5"
# shellcheck disable=SC1091
source /root/.bashrc >/dev/null 2>&1 || true

_ld=""
for _d in "$_g5_spack"/*/lib; do [ -d "$_d" ] && _ld="$_d:$_ld"; done
export LD_LIBRARY_PATH="${_ld}${LD_LIBRARY_PATH:+$LD_LIBRARY_PATH}"

_py=""
for _d in "$_g5_spack"/*/lib/python*/site-packages "$_g5_spack"/root-*/lib/root; do
    [ -d "$_d" ] && _py="$_d:$_py"
done
export PYTHONPATH="${_py}${PYTHONPATH:+$PYTHONPATH}"

# shellcheck disable=SC1090
source "$(ls "$_g5_spack"/dd4hep-*/bin/thisdd4hep.sh | head -1)" >/dev/null 2>&1 || true
# shellcheck disable=SC1090
source "$(ls "$_g5_spack"/geant4-*/bin/geant4.sh | head -1)" >/dev/null 2>&1 || true

_inc=""
for _d in "$_g5_spack"/podio-*/include "$_g5_spack"/edm4hep-*/include "$_g5_spack"/dd4hep-*/include; do
    [ -d "$_d" ] && _inc="$_d${_inc:+:$_inc}"
done
export ROOT_INCLUDE_PATH="${_inc}${ROOT_INCLUDE_PATH:+:$ROOT_INCLUDE_PATH}"

# OpenDataDetector as shipped in the image.
export ODD_PATH=/opt/odd
export LD_LIBRARY_PATH="/opt/odd-install/lib:$LD_LIBRARY_PATH"
export G5_ODD_COMPACT="${G5_ODD_COMPACT:-/opt/odd/xml/OpenDataDetector.xml}"

# From-source overrides go in front of the image's own builds.
if [ -n "${G5_DD4HEP_PREFIX:-}" ]; then
    # shellcheck disable=SC1091
    source "$G5_DD4HEP_PREFIX/bin/thisdd4hep.sh" >/dev/null 2>&1
    export ROOT_INCLUDE_PATH="$G5_DD4HEP_PREFIX/include:$ROOT_INCLUDE_PATH"
    # The detector plugin rebuilt against this DD4hep (stack/build_dd4hep.sh puts it here).
    [ -d "$G5_DD4HEP_PREFIX/odd/lib" ] && export LD_LIBRARY_PATH="$G5_DD4HEP_PREFIX/odd/lib:$LD_LIBRARY_PATH"
fi
if [ -n "${G5_G4_PREFIX:-}" ]; then
    export LD_LIBRARY_PATH="$G5_G4_PREFIX/lib:$LD_LIBRARY_PATH"
    export PATH="$G5_G4_PREFIX/bin:$PATH"
    export CMAKE_PREFIX_PATH="$G5_G4_PREFIX:${CMAKE_PREFIX_PATH:-}"
    export Geant4_DIR="$(ls -d "$G5_G4_PREFIX"/lib/cmake/Geant4* 2>/dev/null | head -1)"
    if [ -z "${G5_DD4HEP_PREFIX:-}" ]; then
        # The image's DD4hep carries an RPATH to the image's Geant4, and RPATH wins over
        # LD_LIBRARY_PATH. Preloading the rebuilt libraries is what makes the stock DD4hep
        # run on them. Both builds must have the same version and configuration (same ABI).
        _pre="$(ls "$G5_G4_PREFIX"/lib/libG4*.so 2>/dev/null | tr '\n' ':')"
        export LD_PRELOAD="${_pre}${LD_PRELOAD:-}"
        unset _pre
    fi
fi
if [ -n "${G5_PLUGIN_PATH:-}" ]; then
    export LD_LIBRARY_PATH="$G5_PLUGIN_PATH:$LD_LIBRARY_PATH"
fi
if [ -n "${G5_PYDEPS:-}" ]; then
    export PYTHONPATH="$G5_PYDEPS:$PYTHONPATH"
fi

# Run-time candidates: G5_PRELOAD is a library to preload in front of the others (an allocator),
# G5_RUN_ENV a list of VAR=value settings separated by spaces.
[ -n "${G5_PRELOAD:-}" ] && export LD_PRELOAD="$G5_PRELOAD${LD_PRELOAD:+:$LD_PRELOAD}"
for _d in ${G5_RUN_ENV:-}; do export "$_d"; done

# Geant4 physics data is not in the image. It is mounted at /g4data (stack/run_in_image.sh).
export GEANT4_DATA_DIR=/g4data
export PYTHONDONTWRITEBYTECODE=1
unset _g5_spack _ld _py _inc _d
