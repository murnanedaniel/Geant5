# Build-level candidates (sourced by buildopt_role.sh). `variant <name>` sets:
#   V_CXX       compile flags added to the image's target flags (-march=x86-64 -mtune=generic)
#   V_LD        flags for linking shared libraries and modules
#   V_CMAKE     more cmake arguments, for Geant4 and DD4hep alike
#   V_BUILD_OF  for a run-time candidate: the variant whose build it runs on
#   V_PRELOAD   library to preload in the run
#   V_RUN_ENV   VAR=value settings for the run
#   V_TREE      name of the source and build directories (the instrumented and the
#               profile-guided build must share them: GCC finds the profile by these paths)
#   V_PROFILE   1: the build needs the profile tar file G5_PROFILE_TAR
#   V_PRELOAD_G4  1: the run preloads the Geant4 libraries of the build
#   V_DD_PATCH  more DD4hep patches, paths in the repository separated by spaces
#   V_LATE      stop tracks past this retarded time in ns (--late-limit of bench/bench.py): changes the
#               output past the readout window: the reference of a bitwise gate needs the same limit
#   V_READOUT   write only what is inside this readout window in ns (--readout-window of bench/bench.py)
#   V_WALK      gamma, neutron or both: --slab-walk of bench/bench.py (docs/benchmarks/integrate_out.md)
#   V_DROP      MeV: drop secondary electrons made in an absorber plate below this energy (docs/benchmarks/em_settings.md)
#   V_EM        limits of that drop per calorimeter, as in --em-settings; none: checked that nothing is dropped
#   V_OFFICIAL  1: the other options of a production (decision 0011): --late-finish hit, --electron-manager lean, --zero-field on
#   V_NULL      world daughters without a field: --null-field of bench/bench.py
#   V_UNIFORM   tracker parts with a constant field of their own: --uniform-field of bench/bench.py
#   V_G4_TAR    a Geant4 install prefix made outside the build (post-link layout), as a tar
#               file holding bo-<variant>-g4; the DD4hep is that of V_BUILD_OF
# No variant but the two znver3 ones changes -march, -ffp-contract or the math flags. Whether
# the output of a variant is that of the reference is what the gates of buildopt_role.sh test.
# Every variant but `image` and `image-tbbmalloc` carries the exact patches of stack/patches
# (the reference `combined` is that build with the image's flags).
variant() {
    V_LATE=""; V_WALK=""; V_READOUT=""; V_NULL=""; V_UNIFORM=""; V_DROP=""; V_EM=""; V_OFFICIAL=""
    local nofield=ECalBarrel,ECalEndcap,HCalBarrel,HCalEndcap,MuonSpectrometer helix=helix:Pixels,PST,ShortStrips,LongStrips
    V_CXX=""; V_LD=""; V_CMAKE=""; V_BUILD_OF=""; V_PRELOAD=""; V_RUN_ENV=""; V_TREE="$1"; V_PROFILE=""; V_PRELOAD_G4=""; V_G4_TAR=""; V_IMAGE=""; V_DD_PATCH=""
    local nointerp="-fno-semantic-interposition -fvisibility-inlines-hidden -fno-plt"
    local tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
    local nameorder=stack/patches/dd4hep/sd-construction-by-name.patch
    local tracks=stack/patches/dd4hep/truth-handler-track-arrays.patch
    case "$1" in
    combined) ;;
    # the image build as shipped (no exact patches), and the same under the TBB allocator
    image) V_IMAGE=1 ;;
    image-tbbmalloc) V_IMAGE=1; V_PRELOAD=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2 ;;
    # (a) link-time optimisation inside each shared library
    lto) V_CMAKE="-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON" ;;
    # (d) calls inside a library bound at link time, calls between libraries without PLT stubs
    link) V_CXX="$nointerp"; V_LD="-Wl,-Bsymbolic-functions" ;;
    lto-link) V_CXX="$nointerp"; V_LD="-Wl,-Bsymbolic-functions"; V_CMAKE="-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON" ;;
    # (b) profile-guided optimisation: the instrumented build, and the build that uses the
    # profile of a training run of the instrumented build (G5_PGO_TRAIN in buildopt_role.sh)
    # Both are on top of lto-link, the build they are compared with.
    pgo-gen) V_TREE=pgo; V_CXX="$nointerp -fprofile-generate -fprofile-update=atomic"; V_LD="-Wl,-Bsymbolic-functions"; V_CMAKE="-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON" ;;
    pgo) V_TREE=pgo; V_PROFILE=1; V_LD="-Wl,-Bsymbolic-functions"; V_CMAKE="-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON"
         V_CXX="$nointerp -fprofile-use -fprofile-correction -Wno-missing-profile -Wno-error=coverage-mismatch" ;;
    # (d) thread-local storage of Geant4 with the initial-exec model on top of lto-link (the image
    # has global-dynamic). Libraries with this model may fail to load with dlopen; the second
    # variant preloads them.
    lto-link-tls) V_CXX="$nointerp"; V_LD="-Wl,-Bsymbolic-functions"; V_CMAKE="-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON -DGEANT4_BUILD_TLS_MODEL=initial-exec -DDD4HEP_IGNORE_GEANT4_TLS=True" ;;
    lto-link-tlsp) V_BUILD_OF=lto-link-tls; V_PRELOAD_G4=1 ;;
    # The same on top of the profile-guided build.
    pgo-tls) V_TREE=pgo; V_PROFILE=1; V_LD="-Wl,-Bsymbolic-functions"
         V_CMAKE="-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON -DGEANT4_BUILD_TLS_MODEL=initial-exec -DDD4HEP_IGNORE_GEANT4_TLS=True"
         V_CXX="$nointerp -fprofile-use -fprofile-correction -Wno-missing-profile -Wno-error=coverage-mismatch" ;;
    pgo-tlsp) V_BUILD_OF=pgo-tls; V_PRELOAD_G4=1 ;;
    # Truth record that stops at the calorimeter entry (decision 0009), on that build: the handler of
    # bench/plugin/src/Geant5CaloTruth.cpp with the stock rule (control), with back-scattered particles
    # that left a tracker hit, and without any particle born at or beyond the calorimeters.
    pgo-tlsp-truth-all) V_BUILD_OF=pgo-tls; V_PRELOAD_G4=1; V_RUN_ENV="G5_CALO_TRUTH=all" ;;
    pgo-tlsp-truth-back) V_BUILD_OF=pgo-tls; V_PRELOAD_G4=1; V_RUN_ENV="G5_CALO_TRUTH=backscatter" ;;
    pgo-tlsp-truth-none) V_BUILD_OF=pgo-tls; V_PRELOAD_G4=1; V_RUN_ENV="G5_CALO_TRUTH=none" ;;
    # (c) post-link layout with BOLT. bolt-base is lto-link linked with relocations kept and
    # without GCC's split of functions into hot and cold parts, which BOLT cannot rewrite.
    # bolt is bolt-base with its Geant4 libraries rewritten by llvm-bolt from the profile of
    # an instrumented training run (G5_BOLT_TRAIN in buildopt_role.sh).
    bolt-base) V_CXX="$nointerp -fno-reorder-blocks-and-partition"; V_LD="-Wl,-Bsymbolic-functions -Wl,--emit-relocs"; V_CMAKE="-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON" ;;
    bolt) V_BUILD_OF=bolt-base; V_G4_TAR="${G5_BOLT_G4_TAR:?variant bolt needs G5_BOLT_G4_TAR}" ;;
    # The same on top of the profile-guided build (the profile of pgo-gen applies: the two
    # flags added here do not change what the instrumented build counts).
    pgo-bolt-base) V_TREE=pgo; V_PROFILE=1; V_LD="-Wl,-Bsymbolic-functions -Wl,--emit-relocs"; V_CMAKE="-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON"
         V_CXX="$nointerp -fno-reorder-blocks-and-partition -fprofile-use -fprofile-correction -Wno-missing-profile -Wno-error=coverage-mismatch" ;;
    pgo-bolt) V_BUILD_OF=pgo-bolt-base; V_G4_TAR="${G5_PGO_BOLT_G4_TAR:?variant pgo-bolt needs G5_PGO_BOLT_G4_TAR}" ;;
    # (f) the instruction set of the nodes (AMD Milan), on top of lto-link. znver3 lets the compiler
    # fuse multiply and add (FMA), which changes rounding: expected not to be bit-identical.
    # znver3-nofma forbids the fusing by the compiler (-ffp-contract=off) while the wider vector
    # instructions are allowed.
    znver3) V_CXX="$nointerp -march=znver3 -mtune=znver3"; V_LD="-Wl,-Bsymbolic-functions"; V_CMAKE="-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON" ;;
    znver3-nofma) V_CXX="$nointerp -march=znver3 -mtune=znver3 -ffp-contract=off"; V_LD="-Wl,-Bsymbolic-functions"; V_CMAKE="-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON" ;;
    # Test of the hit-order finding (docs/benchmarks/hit_order.md): the combined build with the
    # Geant4 sensitive detectors created in name order, and the same under the TBB allocator.
    sdorder) V_DD_PATCH=bench/jobs/ordertest/sd-construction-by-name.patch ;;
    sdorder-tbbmalloc) V_BUILD_OF=sdorder; V_PRELOAD=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2 ;;
    # The name-order patch of stack/patches/dd4hep (PI decision 0008: the order of hits within a
    # collection is free) on the combined build and on the profile-guided builds, alone and under
    # the TBB allocator. The profile is that of pgo-gen, taken without the patch.
    nameorder) V_DD_PATCH=$nameorder ;;
    nameorder-tbbmalloc) V_BUILD_OF=nameorder; V_PRELOAD=$tbb ;;
    pgo-name) V_TREE=pgo; V_PROFILE=1; V_LD="-Wl,-Bsymbolic-functions"; V_CMAKE="-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON"; V_DD_PATCH=$nameorder
         V_CXX="$nointerp -fprofile-use -fprofile-correction -Wno-missing-profile -Wno-error=coverage-mismatch" ;;
    pgo-name-tbbmalloc) V_BUILD_OF=pgo-name; V_PRELOAD=$tbb ;;
    pgo-tls-name) V_TREE=pgo; V_PROFILE=1; V_LD="-Wl,-Bsymbolic-functions"; V_DD_PATCH=$nameorder
         V_CMAKE="-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON -DGEANT4_BUILD_TLS_MODEL=initial-exec -DDD4HEP_IGNORE_GEANT4_TLS=True"
         V_CXX="$nointerp -fprofile-use -fprofile-correction -Wno-missing-profile -Wno-error=coverage-mismatch" ;;
    pgo-tlsp-name) V_BUILD_OF=pgo-tls-name; V_PRELOAD_G4=1 ;;
    pgo-tlsp-name-tbbmalloc) V_BUILD_OF=pgo-tls-name; V_PRELOAD_G4=1; V_PRELOAD=$tbb ;;
    # Idea X19: the truth handler with an array of track records, on the combined build and on the full stack
    tracks) V_DD_PATCH=$tracks ;;
    pgo-tls-name-tracks) V_TREE=pgo; V_PROFILE=1; V_LD="-Wl,-Bsymbolic-functions"; V_DD_PATCH="$nameorder $tracks"
         V_CMAKE="-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON -DGEANT4_BUILD_TLS_MODEL=initial-exec -DDD4HEP_IGNORE_GEANT4_TLS=True"
         V_CXX="$nointerp -fprofile-use -fprofile-correction -Wno-missing-profile -Wno-error=coverage-mismatch" ;;
    pgo-tlsp-name-tracks-tbbmalloc-walk) V_BUILD_OF=pgo-tls-name-tracks; V_PRELOAD_G4=1; V_PRELOAD=$tbb; V_WALK=both ;;
    pgo-tlsp-name-tracks-tbbmalloc-w25-walk) V_BUILD_OF=pgo-tls-name-tracks; V_PRELOAD_G4=1; V_PRELOAD=$tbb; V_LATE=25.5; V_WALK=both ;;
    pgo-tlsp-name-tracks-tbbmalloc) V_BUILD_OF=pgo-tls-name-tracks; V_PRELOAD_G4=1; V_PRELOAD=$tbb ;;
    # The full stack with the time limit of the 25 ns readout window (decision 0010,
    # docs/benchmarks/readout_window.md).
    pgo-tlsp-name-tracks-tbbmalloc-w25-walk-drop) V_BUILD_OF=pgo-tls-name-tracks; V_PRELOAD_G4=1; V_PRELOAD=$tbb; V_LATE=25.5; V_WALK=both; V_DROP=0.3 ;;
    # All options of a production with the 25 ns window, without and with the drop chosen in docs/benchmarks/em_settings.md
    official) V_BUILD_OF=pgo-tls-name-tracks; V_PRELOAD_G4=1; V_PRELOAD=$tbb; V_LATE=25.5; V_WALK=both; V_OFFICIAL=1; V_EM=none ;;
    official-drop) V_BUILD_OF=pgo-tls-name-tracks; V_PRELOAD_G4=1; V_PRELOAD=$tbb; V_LATE=25.5; V_WALK=both; V_OFFICIAL=1; V_EM=deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3 ;;
    pgo-tlsp-name-tbbmalloc-w25) V_BUILD_OF=pgo-tls-name; V_PRELOAD_G4=1; V_PRELOAD=$tbb; V_LATE=25.5 ;;
    # The same with photons, or photons and neutrons, crossing the ECal slabs without a Geant4 step per plane.
    pgo-tlsp-name-tbbmalloc-w25-walkg) V_BUILD_OF=pgo-tls-name; V_PRELOAD_G4=1; V_PRELOAD=$tbb; V_LATE=25.5; V_WALK=gamma ;;
    pgo-tlsp-name-tbbmalloc-w25-walk) V_BUILD_OF=pgo-tls-name; V_PRELOAD_G4=1; V_PRELOAD=$tbb; V_LATE=25.5; V_WALK=both ;;
    # The same with the 25 ns readout window applied before the event is written (bench/jobs/readout_in_job_node.sh).
    pgo-tlsp-name-tbbmalloc-w25-walk-in25) V_BUILD_OF=pgo-tls-name; V_PRELOAD_G4=1; V_PRELOAD=$tbb; V_LATE=25.5; V_WALK=both; V_READOUT=25 ;;
    pgo-tlsp-name-tbbmalloc-walk-in25) V_BUILD_OF=pgo-tls-name; V_PRELOAD_G4=1; V_PRELOAD=$tbb; V_WALK=both; V_READOUT=25 ;;
    # And both on the DD4hep whose truth handler keeps track arrays (idea X19).
    pgo-tlsp-name-tracks-tbbmalloc-w25-walk-in25) V_BUILD_OF=pgo-tls-name-tracks; V_PRELOAD_G4=1; V_PRELOAD=$tbb; V_LATE=25.5; V_WALK=both; V_READOUT=25 ;;
    pgo-tlsp-name-tracks-tbbmalloc-walk-in25) V_BUILD_OF=pgo-tls-name-tracks; V_PRELOAD_G4=1; V_PRELOAD=$tbb; V_WALK=both; V_READOUT=25 ;;
    # The walk on the image build and on the combined build, without and with the time limit.
    image-walk) V_IMAGE=1; V_WALK=both ;;
    image-w25) V_IMAGE=1; V_LATE=25.5 ;;
    image-w25-walk) V_IMAGE=1; V_LATE=25.5; V_WALK=both ;;
    combined-w25) V_BUILD_OF=combined; V_LATE=25.5 ;;
    combined-walk) V_BUILD_OF=combined; V_WALK=both ;;
    combined-w25-walk) V_BUILD_OF=combined; V_LATE=25.5; V_WALK=both ;;
    pgo-tlsp-name-tbbmalloc-walk) V_BUILD_OF=pgo-tls-name; V_PRELOAD_G4=1; V_PRELOAD=$tbb; V_WALK=both ;;
    # The same stack and limit without a field in the calorimeters and the muon system, and with the exact helix in the
    # uniform tracker field on top (docs/benchmarks/field_navigation.md).
    pgo-tlsp-name-tbbmalloc-w25-null) V_BUILD_OF=pgo-tls-name; V_PRELOAD_G4=1; V_PRELOAD=$tbb; V_LATE=25.5; V_NULL=$nofield ;;
    pgo-tlsp-name-tbbmalloc-w25-nullhelix) V_BUILD_OF=pgo-tls-name; V_PRELOAD_G4=1; V_PRELOAD=$tbb; V_LATE=25.5; V_NULL=$nofield; V_UNIFORM=$helix ;;
    # (e) another allocator under the combined build: the TBB allocator that the image ships
    tbbmalloc) V_BUILD_OF=combined; V_PRELOAD=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2 ;;
    *) echo "unknown variant $1" >&2; return 1 ;;
    esac
}
