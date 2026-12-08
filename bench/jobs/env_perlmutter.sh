# Site settings for NERSC Perlmutter. Source this before submitting a job script.
# Everything a job needs from the site is in these variables; nothing else is hard-wired.
#
#   G5_WORK     shared directory for inputs, caches and result files
#   G5_SCRATCH  fast scratch for the EDM4hep outputs of the runs
#   G5_INPUT    the golden HepMC3 input (docs/benchmarks/golden_unit.md gives its checksum)
#   G5_G4DATA_SRC  Geant4 datasets, a directory or one tar file; jobs unpack them to node-local /tmp
export G5_WORK="${G5_WORK:-/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp0}"
export G5_SCRATCH="${G5_SCRATCH:-${PSCRATCH:-/tmp}/geant5_wp0}"
export G5_INPUT="${G5_INPUT:-$G5_WORK/data/golden/ttbar_pu0_1024.hepmc3}"
export G5_G4DATA_SRC="${G5_G4DATA_SRC:-$G5_WORK/cache/g4data}"
export G5_PLUGIN_PATH="${G5_PLUGIN_PATH:-$G5_WORK/cache/plugin}"
export G5_PYDEPS="${G5_PYDEPS:-$G5_WORK/cache/pydeps}"
export G5_ACCOUNT="${G5_ACCOUNT:-m4958}"
