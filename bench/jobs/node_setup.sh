# Sourced by the per-node role scripts. Stages the Geant4 data on the node and defines
# `inimage`, which runs a command in the pinned image with the benchmark environment.
set -uo pipefail
: "${G5_WORK:?source bench/jobs/env_perlmutter.sh (or your site file) first}"
G5_REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export G5_GIT_COMMIT="${G5_GIT_COMMIT:-$(git -C "$G5_REPO_DIR" rev-parse HEAD)$(git -C "$G5_REPO_DIR" status --porcelain | head -1 | sed 's/.*/-dirty/')}"

# Geant4 datasets: about 2 GB, copied once per node to memory-backed /tmp so that start-up
# does not depend on the shared file system.
export G5_G4DATA="/tmp/g5_g4data_$USER"
# G5_NO_G4DATA=1: a job that runs no Geant4.
if [ -z "${G5_NO_G4DATA:-}" ] && [ ! -f "$G5_G4DATA/.complete" ]; then
    mkdir -p "$G5_G4DATA"
    if [ -f "$G5_G4DATA_SRC" ]; then
        # One tar file: seconds. A directory of small files on a shared file system: minutes.
        tar -xf "$G5_G4DATA_SRC" -C "$G5_G4DATA"
    else
        for d in "$G5_G4DATA_SRC"/*/; do
            # -L: the source may be a tree of links. Links that point back into their own
            # directory make cp complain; the data itself is copied.
            cp -rL "$d" "$G5_G4DATA"/ 2>/dev/null || true
        done
    fi
    n=$(ls -d "$G5_G4DATA"/*/ 2>/dev/null | wc -l)
    if [ "$n" -ge 12 ]; then touch "$G5_G4DATA/.complete"; else echo "only $n Geant4 datasets staged in $G5_G4DATA" >&2; fi
fi

# G5_EXTRA_MOUNTS: more host directories for the container, for example where G5_INPUT lives.
export G5_MOUNTS="$G5_WORK:$G5_SCRATCH:/tmp${G5_EXTRA_MOUNTS:+:$G5_EXTRA_MOUNTS}"
inimage() { "$G5_REPO_DIR/stack/run_in_image.sh" "$@"; }
bench() { inimage python3 "$G5_REPO_DIR/bench/bench.py" "$@"; }
stamp() { echo "[$(date -u +%H:%M:%S) $(hostname)] $*"; }
