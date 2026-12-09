# Configurations of the calorimeter stepping study (docs/benchmarks/calo_steps.md), sourced by the job
# scripts. calo_config <name> sets CALO_BUILD (stock: the image build; combined: Geant4 and DD4hep rebuilt
# with the patches of stack/patches) and CALO_STEERING (options of stack/ddsim_golden.py, split at spaces).
calo_config() {
    local calo="--hepem-region ECalBarrelRegion --hepem-region ECalEndcapRegion --hepem-region HCalBarrelRegion --hepem-region HCalEndcapRegion"
    local wdt="--woodcock ECalBarrelRegion --woodcock ECalEndcapRegion"
    CALO_BUILD=combined
    case "$1" in
    stock) CALO_BUILD=stock; CALO_STEERING="" ;;
    combined) CALO_STEERING="" ;;
    gg) CALO_STEERING="--ui /process/em/UseGeneralProcess~true" ;;         # ~ stands for a space in a UI command
    twm) CALO_STEERING="--ui /process/em/transportationWithMsc~Enabled" ;;
    hepem) CALO_STEERING="--hepem" ;;                                  # e-, e+, gamma on G4HepEm everywhere
    hepem_wdt) CALO_STEERING="--hepem $wdt" ;;
    hepem_nomsteps) CALO_STEERING="--hepem --hepem-no-multiple-steps" ;;
    hepem_nomsteps_wdt) CALO_STEERING="--hepem --hepem-no-multiple-steps $wdt" ;;
    hepem_e) CALO_STEERING="--hepem --hepem-particles electrons" ;;    # gamma stays on the Geant4 processes
    hepem_g) CALO_STEERING="--hepem --hepem-particles gamma" ;;        # e-, e+ stay on the Geant4 processes
    hepem_g_wdt) CALO_STEERING="--hepem --hepem-particles gamma $wdt" ;;
    # The hepem_calo* configurations are kept as a record of what was submitted. ddsim_golden.py refuses
    # them now: tracks that entered a region were not handed to G4HepEm (docs/benchmarks/calo_steps.md).
    hepem_calo) CALO_STEERING="--hepem $calo" ;;                       # G4HepEm inside the four calorimeter regions only
    hepem_calo_wdt) CALO_STEERING="--hepem $calo $wdt" ;;
    hepem_calo_e) CALO_STEERING="--hepem --hepem-particles electrons $calo" ;;
    hepem_calo_g_wdt) CALO_STEERING="--hepem --hepem-particles gamma $calo $wdt" ;;
    *) echo "unknown configuration $1" >&2; return 2 ;;
    esac
}
