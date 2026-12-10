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
# G5_CALO_PGO_TARS="<tar> <tar>": also unpacks the profile-guided build of
# bench/jobs/buildopt_role.sh (bo-pgo-g4 and bo-pgo-dd4hepmt, from its build cache) and builds
# G4HepEm and the two plugins against it under /tmp/g5install/wp4pgo, with the image's flags
# (the profile holds no counts for G4HepEm). Configurations named pgo-<name> run on it.
logs="${1:?log dir}"
source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
P=/tmp/g5install/wp4
h="$(hostname)"
# What a stack is built from. A stack left on this node by another version is built again.
src="${G5_SOURCES:?set G5_SOURCES}"
: "${G5_HEPEM_SRC:?set G5_HEPEM_SRC to a G4HepEm checkout}"
key="$( { cd "$G5_REPO_DIR" && cat stack/patches/geant4/*.patch stack/patches/dd4hep/*.patch stack/*.sh stack/image.env \
              bench/hepem/build.sh bench/hepem/CMakeLists.txt bench/hepem/src/* bench/plugin/build.sh bench/plugin/CMakeLists.txt bench/plugin/src/*
          sha256sum < "$src/geant4.tar.gz"; git -C "$src/DD4hep" rev-parse HEAD; git -C "$G5_HEPEM_SRC" rev-parse HEAD; } | sha256sum | cut -c1-16)"
built() { [ -f "$1/.complete" ] && [ "$(cat "$1/.complete")" = "$2" ]; }
pgo_stack() {
    local Q=/tmp/g5install/wp4pgo t
    local qkey="$key $(sha256sum $G5_CALO_PGO_TARS | cut -c1-16 | paste -sd' ')"
    built "$Q" "$qkey" && return 0
    rm -rf "$Q" /tmp/g5build/wp4pgo-hepem /tmp/g5install/bo-pgo-g4 /tmp/g5install/bo-pgo-dd4hepmt
    mkdir -p "$Q" "$logs"
    for t in $G5_CALO_PGO_TARS; do tar -xf "$t" -C /tmp/g5install || return 1; done
    [ -d /tmp/g5install/bo-pgo-g4 ] && [ -d /tmp/g5install/bo-pgo-dd4hepmt ] || return 1
    G5_BUILD_JOBS=64 G5_G4_PREFIX=/tmp/g5install/bo-pgo-g4 G5_DD4HEP_PREFIX=/tmp/g5install/bo-pgo-dd4hepmt \
        inimage "$G5_REPO_DIR/bench/hepem/build.sh" "$G5_HEPEM_SRC" /tmp/g5build/wp4pgo-hepem "$Q" > "$logs/build_pgo_hepem_$h.log" 2>&1 || return 1
    G5_G4_PREFIX=/tmp/g5install/bo-pgo-g4 G5_DD4HEP_PREFIX=/tmp/g5install/bo-pgo-dd4hepmt \
        inimage "$G5_REPO_DIR/bench/plugin/build.sh" "$Q/benchplugin" > "$logs/build_pgo_benchplugin_$h.log" 2>&1 || return 1
    sha256sum $G5_CALO_PGO_TARS > "$logs/pgo_tars_$h.txt"
    echo "$qkey" > "$Q/.complete"
}
if [ -n "${G5_CALO_PGO_TARS:-}" ]; then pgo_stack & pgo_pid=$!; fi
pgo_done() { [ -z "${pgo_pid:-}" ] || wait "$pgo_pid" || { stamp "profile-guided stack failed"; exit 1; }; }
built "$P" "$key" && { pgo_done; stamp "stack already built in $P"; exit 0; }
rm -rf "$P" /tmp/g5build/wp4-geant4 /tmp/g5build/wp4-dd4hep /tmp/g5build/wp4-hepem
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
echo "$key" > "$P/.complete"
pgo_done
stamp "stack built in $(( $(date +%s) - t0 )) s"
