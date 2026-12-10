#!/usr/bin/env bash
# R01: content fingerprints of sim_with_tracks.root, the EDM4hep file that tracking hands to Pandora, for the current
# and the changed particle writer. One node. The other tracking outputs are covered by bench/jobs/r01_role.sh.
#   sbatch ... bench/jobs/r01_sim_compare.sh <directory with cur/runs and fix/runs> [run]...
set -uo pipefail
base="${1:?directory of the arms}"; shift
res="${G5_RESULTS:?}/$SLURM_JOB_ID"; mkdir -p "$res"
mkdir -p "/tmp/g5_g4data_$USER" && touch "/tmp/g5_g4data_$USER/.complete"
source "${G5_REPO_DIR:?}/bench/jobs/node_setup.sh"
export PYTHONWARNINGS=ignore
fp="$G5_REPO_DIR/bench/chain/fingerprint.py"
for r in "${@:-0}"; do
    for arm in cur fix; do
        stamp "run $r $arm"
        inimage python3 "$fp" make "$base/$arm/runs/$r/sim_with_tracks.root" --root "$base/$arm" \
            -o "$res/fp_sim_${arm}_$r.json.gz" --workers 48 2>&1 | tail -3
    done
    inimage python3 "$fp" compare "$res/fp_sim_cur_$r.json.gz" "$res/fp_sim_fix_$r.json.gz" --json "$res/cmp_sim_$r.json"
done
stamp "done"
