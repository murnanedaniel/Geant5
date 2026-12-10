# Sourced by em_screen_node.sh and em_physics_node.sh, with the record directory: plugin, production build, libraries to preload ($preload).
rec="$1"; mkdir -p "$rec"
if [ -z "${G5_PLUGIN_PATH:-}" ]; then   # built against the image, as for every build of Geant4
    export G5_PLUGIN_PATH="$G5_SCRATCH/plugin"; mkdir -p "$G5_PLUGIN_PATH"
    inimage bash "$here/bench/plugin/build.sh" "$G5_PLUGIN_PATH" > "$rec/build_plugin.log" 2>&1 || { tail "$rec/build_plugin.log"; exit 3; }
fi
preload=""
if [ -n "${G5_SCREEN_TAR:-}" ]; then
    b="$(tar -tf "$G5_SCREEN_TAR" | cut -d/ -f1 | sort -u | sed -n 's/-g4$//p')"
    # The builds carry their path: they have to be in /tmp/g5install.
    mkdir -p /tmp/g5install; [ -d "/tmp/g5install/$b-g4" ] || tar -xf "$G5_SCREEN_TAR" -C /tmp/g5install || exit 3
    export G5_G4_PREFIX="/tmp/g5install/$b-g4" G5_DD4HEP_PREFIX="/tmp/g5install/$b-dd4hep"
    if [ -n "${G5_SCREEN_TAR_MT:-}" ]; then   # DD4hep with the per-event seeding patch: the vertex and the random numbers of an event do not depend on the thread
        [ -d "/tmp/g5install/$b-dd4hepmt" ] || tar -xf "$G5_SCREEN_TAR_MT" -C /tmp/g5install || exit 3
        export G5_DD4HEP_PREFIX="/tmp/g5install/$b-dd4hepmt"; [ -d "$G5_DD4HEP_PREFIX" ] || exit 3
    fi
    preload="$(ls "$G5_G4_PREFIX"/lib/libG4*.so | paste -sd:):/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2"
fi
{ git -C "$here" rev-parse HEAD; git -C "$here" status --short; sha256sum "$G5_PLUGIN_PATH"/*.so "$G5_INPUT" ${G5_SCREEN_TAR:+"$G5_SCREEN_TAR"}; } > "$rec/code.txt"
