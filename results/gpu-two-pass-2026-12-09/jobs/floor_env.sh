# full build stack of PR 55: profile-guided, TLS initial-exec, name order, TBB allocator
source /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/env_wp5.sh
unset G5_RUN_ARGS G5_EXTRA_MOUNTS
export G5_REPO_DIR=$W/wp5/Geant5_floor G5_PLUGIN_PATH=$W/wp5/cache/plugin_floor
B=$W/wp2/cache/builds/pgo-tls-name-8a581309f950.tar
stack_on() {
  mkdir -p /tmp/g5install
  [ -f /tmp/g5install/.wp5_$(basename $B) ] || { tar -xf $B -C /tmp/g5install && touch /tmp/g5install/.wp5_$(basename $B); } || return 1
  export G5_G4_PREFIX=/tmp/g5install/bo-pgo-tls-name-g4 G5_DD4HEP_PREFIX=/tmp/g5install/bo-pgo-tls-name-dd4hep
  export G5_PRELOAD="$(ls $G5_G4_PREFIX/lib/libG4*.so | paste -sd:):/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2"
}
