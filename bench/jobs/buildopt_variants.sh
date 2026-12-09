# Build-level candidates (sourced by buildopt_role.sh). `variant <name>` sets:
#   V_CXX       compile flags added to the image's target flags (-march=x86-64 -mtune=generic)
#   V_LD        flags for linking shared libraries and modules
#   V_CMAKE     more cmake arguments, for Geant4 and DD4hep alike
#   V_BUILD_OF  for a run-time candidate: the variant whose build it runs on
#   V_PRELOAD   library to preload in the run
#   V_RUN_ENV   VAR=value settings for the run
# No variant here changes -march, -ffp-contract or the math flags, so the arithmetic of
# every build is that of the image build. Every variant carries the exact patches of
# stack/patches (the reference `combined` is that build with the image's flags).
variant() {
    V_CXX=""; V_LD=""; V_CMAKE=""; V_BUILD_OF=""; V_PRELOAD=""; V_RUN_ENV=""
    local nointerp="-fno-semantic-interposition -fvisibility-inlines-hidden -fno-plt"
    case "$1" in
    combined) ;;
    # (a) link-time optimisation inside each shared library
    lto) V_CMAKE="-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON" ;;
    # (d) calls inside a library bound at link time, calls between libraries without PLT stubs
    link) V_CXX="$nointerp"; V_LD="-Wl,-Bsymbolic-functions" ;;
    lto-link) V_CXX="$nointerp"; V_LD="-Wl,-Bsymbolic-functions"; V_CMAKE="-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON" ;;
    # (e) another allocator under the combined build: the TBB allocator that the image ships
    tbbmalloc) V_BUILD_OF=combined; V_PRELOAD=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2 ;;
    *) echo "unknown variant $1" >&2; return 1 ;;
    esac
}
