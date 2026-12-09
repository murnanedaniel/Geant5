#!/usr/bin/env bash
# Builds, on node-local disk, the stack of the calorimeter stepping study
# (docs/benchmarks/calo_steps.md) under /tmp/g5install/wp4:
#   geant4      Geant4 11.3.2 with the patches of stack/patches/geant4
#   dd4hep      DD4hep with the patches of stack/patches/dd4hep, built against it (with the ODD plugin)
#   g4hepem     G4HepEm (G5_HEPEM_SRC, a checkout on the shared file system) against that Geant4
#   plugin      libGeant5HepEm.so (bench/hepem)
#   benchplugin libGeant5Bench.so (bench/plugin)
#   calo_stack.sh <log dir>
# Needs G5_SOURCES (stack/fetch_sources.sh) and G5_HEPEM_SRC. Does nothing if the stack is there.
logs="${1:?log dir}"
source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
P=/tmp/g5install/wp4
h="$(hostname)"
[ -f "$P/.complete" ] && { stamp "stack already built in $P"; exit 0; }
src="${G5_SOURCES:?set G5_SOURCES}"
: "${G5_HEPEM_SRC:?set G5_HEPEM_SRC to a G4HepEm checkout}"
mkdir -p /tmp/g5src /tmp/g5build "$P" "$logs"
export G5_BUILD_JOBS=128 G5_DD4HEP_PATCHES=0
t0=$(date +%s)
[ -d /tmp/g5src/geant4-v11.3.2 ] || tar -xzf "$src/geant4.tar.gz" -C /tmp/g5src
rm -rf /tmp/g5src/wp4-geant4 /tmp/g5src/wp4-dd4hep
"$G5_REPO_DIR/stack/patch_source.sh" /tmp/g5src/geant4-v11.3.2 /tmp/g5src/wp4-geant4 "$G5_REPO_DIR"/stack/patches/geant4/*.patch \
    > "$logs/patch_geant4_$h.log" 2>&1 || { stamp "Geant4 patches did not apply"; exit 1; }
"$G5_REPO_DIR/stack/patch_source.sh" "$src/DD4hep" /tmp/g5src/wp4-dd4hep "$G5_REPO_DIR"/stack/patches/dd4hep/*.patch \
    > "$logs/patch_dd4hep_$h.log" 2>&1 || { stamp "DD4hep patches did not apply"; exit 1; }
inimage "$G5_REPO_DIR/stack/build_geant4.sh" /tmp/g5src/wp4-geant4 /tmp/g5build/wp4-geant4 "$P/geant4" > "$logs/build_geant4_$h.log" 2>&1 \
    || { stamp "Geant4 build failed"; exit 1; }
G5_G4_PREFIX="$P/geant4" inimage "$G5_REPO_DIR/stack/build_dd4hep.sh" /tmp/g5src/wp4-dd4hep /tmp/g5build/wp4-dd4hep "$P/dd4hep" \
    > "$logs/build_dd4hep_$h.log" 2>&1 || { stamp "DD4hep build failed"; exit 1; }
G5_G4_PREFIX="$P/geant4" G5_DD4HEP_PREFIX="$P/dd4hep" inimage "$G5_REPO_DIR/bench/hepem/build.sh" "$G5_HEPEM_SRC" /tmp/g5build/wp4-hepem "$P" \
    > "$logs/build_hepem_$h.log" 2>&1 || { stamp "G4HepEm build failed"; exit 1; }
G5_G4_PREFIX="$P/geant4" G5_DD4HEP_PREFIX="$P/dd4hep" inimage "$G5_REPO_DIR/bench/plugin/build.sh" "$P/benchplugin" \
    > "$logs/build_benchplugin_$h.log" 2>&1 || { stamp "bench plugin build failed"; exit 1; }
{ echo "hepem $(git -C "$G5_HEPEM_SRC" rev-parse HEAD 2>/dev/null || echo unknown)"
  echo "dd4hep $(git -C "$src/DD4hep" rev-parse HEAD 2>/dev/null || echo unknown)"
  echo "geant4 $(sha256sum "$src/geant4.tar.gz" | cut -d' ' -f1)"
  sha256sum "$G5_REPO_DIR"/stack/patches/geant4/*.patch "$G5_REPO_DIR"/stack/patches/dd4hep/*.patch | sed "s|$G5_REPO_DIR/||"
} > "$logs/stack_inputs_$h.txt"
gzip -f "$logs"/build_*_"$h".log
touch "$P/.complete"
stamp "stack built in $(( $(date +%s) - t0 )) s"
