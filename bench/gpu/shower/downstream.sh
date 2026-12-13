#!/bin/bash
# The reference and candidate use the same run numbers and event order.
# Both Geant4 passes already apply the time window. No second truncation.
set -eo pipefail
A=$(realpath ..)
W=$(realpath "$A/../..")
O=$A/chain-$SLURM_JOB_ID
pool=$A/pool-${1:?source job}
label=${2:?reference or screen}
mkdir -p "$O"/{input,results,summaries,g4}
source bench/jobs/env_perlmutter.sh
unset G5_PRELOAD G5_PLUGIN_PATH G5_WINDOW G5_EVENT_ORDER G5_G4_PREFIX G5_DD4HEP_PREFIX
export G5_CML_REPO="$W/wp3/cml"
export G5_CML_SETUP=/global/cfs/cdirs/m4958/usr/danieltm/ColliderML/software/colliderml-prod-v23/scripts/cli/setup_container_env.sh
export G5_CML_MOUNTS=/global/cfs/cdirs/m4958:/pscratch/sd/d/danieltm
export G5_ANALYSIS_PYTHON=/global/common/software/nersc/pe/conda-envs/26.11.0/python-3.13/nersc-python/bin/python
export G5_SCRATCH=$O G5_EXTRA_MOUNTS=$A G5_REF_EVENTS=32 G5_REF_DIGI_THREADS=8
export G5_REF_GROUP="$label" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
python3 - "$pool" "$label" "$O" "$G5_INPUT" <<'PY'
from pathlib import Path
import hashlib,json,sys
sys.path.insert(0,"bench")
from bench import slice_inputs,sha256_of
pool,tag,output,source=sys.argv[1:]
folder=Path(output)
meta=json.loads((Path(pool)/(tag+'.json')).read_text())
assert meta['input']['sha256']==sha256_of(source)
layout=meta['layout']
assert meta['pool']['all_ok'] and layout['threads']==1 and layout['procs']==4
assert layout['events_per_proc']==32 and layout['first_event']==128 and layout['seed']==53001
specs=[dict(tag=f'w{i:03}',input=source,skip=128+32*i,events=32) for i in range(4)]
slice_inputs(specs,folder/'input')
for index,spec in enumerate(specs):
    run=1000+index
    origin=Path(pool)/tag/spec['tag']/'edm4hep.root'
    assert origin.stat().st_size>0
    dest=folder/'g4'/f'run_{run}'
    dest.mkdir()
    (dest/'serial.root').symlink_to(origin)
    (dest/'.done').write_text(sha256_of(origin))
    Path(spec['input']).rename(folder/'input'/f'{run}.hepmc')
PY
export G5_NO_G4DATA=1
source bench/jobs/node_setup.sh
export G5_G4DATA=$G5_WORK/cache/g4data
pids=()
for d in "$O"/g4/run_*; do
  inimage python3 bench/gpu/shower/serial.py "$d/serial.root" "$d/edm4hep.root" "$G5_REF_EVENTS" "$O/input/${d##*_}.hepmc" > "$d/serial.log" 2>&1 &
  pids+=($!)
done
for pid in "${pids[@]}"; do wait "$pid"; done
bash bench/gate/reference_chain.sh "$O/g4" "$O/reco" "$O/results" "$O/summaries" "$O/input" 1000 1001 1002 1003
if [[ "$label" == screen ]]; then
  ref="$A/chain-${3:?reference chain}/summaries"
  rc=0
  "$G5_ANALYSIS_PYTHON" bench/gate/physics_gate.py \
    --ref "$ref"/run_*.parquet --test "$O"/summaries/run_*.parquet \
    --subset '1000:0-31,1001:0-31,1002:0-31,1003:0-31' --test-produced-by "$1" \
    --expect-ref-events 128 --expect-test-events 128 --expect-ref-runs 4 --expect-test-runs 4 \
    --result "$O/gate.json" > "$O/gate.log" 2>&1 || rc=$?
  [[ $rc == 0 || $rc == 1 || $rc == 2 || $rc == 4 ]] && test -s "$O/gate.json" || exit 3
  echo "$rc" > "$O/verdict"
  cat "$O/gate.log"
fi
