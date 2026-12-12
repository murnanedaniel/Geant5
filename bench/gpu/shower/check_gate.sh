#!/bin/bash
set -euo pipefail
A=$(realpath ..)
D=bench/gpu/shower
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
python=/global/common/software/nersc/pe/conda-envs/26.11.0/python-3.13/nersc-python/bin/python
for job in "$@"; do
  gate="$A/chain-$job/gate.json"
  dest="$A/gate-check-$job"
  mkdir "$dest"
  "$python" "$D/verify_gate.py" "$gate" "$dest/verdicts.csv"
  "$python" "$D/check_pairs.py" "$gate" "$dest/influence.csv"
done
