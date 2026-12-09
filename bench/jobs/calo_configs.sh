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
    hepem_calo) CALO_STEERING="--hepem $calo" ;;                       # G4HepEm inside the four calorimeter regions only
    hepem_calo_wdt) CALO_STEERING="--hepem $calo $wdt" ;;
    hepem_calo_e) CALO_STEERING="--hepem --hepem-particles electrons $calo" ;;
    hepem_calo_g_wdt) CALO_STEERING="--hepem --hepem-particles gamma $calo $wdt" ;;
    # Neutron study (docs/benchmarks/neutrons.md): neutron time limit, all-track time limit, neutron energy limit.
    n_t*) CALO_STEERING="--neutron-time ${1#n_t}" ;;                    # n_t1000: neutrons stopped after 1000 ns
    all_t*) CALO_STEERING="--all-time ${1#all_t}" ;;                    # all_t100: every track stopped after 100 ns
    n_e*) CALO_STEERING="--neutron-ekin ${1#n_e}" ;;                    # n_e0.01: neutrons stopped below 10 keV
    ngen) CALO_STEERING="--neutron-general" ;;                          # one G4NeutronGeneralProcess, no cut changed
    stock_ngen) CALO_BUILD=stock; CALO_STEERING="--neutron-general" ;;   # the same on the stock build (no cross-section cache)
    nwdt) CALO_STEERING="--neutron-woodcock ECalBarrelRegion --neutron-woodcock ECalEndcapRegion" ;;   # Woodcock tracking of neutrons in the ECals
    defer*) CALO_STEERING="--defer-retarded ${1#defer}" ;;        # defer50: late tracks after the prompt ones
    drop*) CALO_STEERING="--defer-retarded ${1#drop} --defer-drop" ;;   # drop50: the same prompt transport, late tracks dropped
    shadow) CALO_STEERING="--shadow-retarded" ;;   # counts what retarded-time rules would remove; changes nothing
    rt*_c*) x=${1#rt}; CALO_STEERING="--retarded-time ${x%_c*} --calo-retarded-time ${x#*_c}" ;;   # e.g. rt50_c10.5
    rt*) CALO_STEERING="--retarded-time ${1#rt}" ;;   # every track at retarded time t - |x|/c
    ncalo_t*) CALO_STEERING="--neutron-time ${1#ncalo_t} --time-cut-region ECalBarrelRegion --time-cut-region ECalEndcapRegion --time-cut-region HCalBarrelRegion --time-cut-region HCalEndcapRegion" ;;
    *) echo "unknown configuration $1" >&2; return 2 ;;
    esac
}
