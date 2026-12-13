#!/bin/bash
# The run ID sets the Geant4 seed, the input digest, and the digitizer unit.
set -eo pipefail
A=$(realpath ..)
W=$(realpath "$A/../..")
O=$A/chain-$SLURM_JOB_ID
pool=$A/pool-${1:?production job}
input=/pscratch/sd/d/danieltm/geant5_gate/ref/input
mkdir -p "$O"/{results,summaries,g4}
source bench/jobs/env_perlmutter.sh
unset G5_PRELOAD G5_PLUGIN_PATH G5_WINDOW G5_EVENT_ORDER G5_G4_PREFIX G5_DD4HEP_PREFIX
export G5_CML_REPO="$W/wp3/cml"
export G5_CML_SETUP=/global/cfs/cdirs/m4958/usr/danieltm/ColliderML/software/colliderml-prod-v23/scripts/cli/setup_container_env.sh
export G5_CML_MOUNTS=/global/cfs/cdirs/m4958:/pscratch/sd/d/danieltm
export G5_ANALYSIS_PYTHON=/global/common/software/nersc/pe/conda-envs/26.11.0/python-3.13/nersc-python/bin/python
export G5_SCRATCH=$O G5_EXTRA_MOUNTS="$A:$input" G5_REF_EVENTS=64 G5_REF_DIGI_THREADS=12
export G5_REF_GROUP=production PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 G5_NO_G4DATA=1
source bench/jobs/node_setup.sh
export G5_G4DATA=$G5_WORK/cache/g4data
python3 - "$W/wp9" "$pool" "$O" "$input" <<'PY'
from pathlib import Path
import json,sys,hashlib
reference,pool,out,source=map(Path,sys.argv[1:])
plan=json.loads(Path("results/em-tuning-2026-12-11/gate_final/drop_alone.json").read_text())
files=plan["info"]["test_files_sha256"]
assert len(files)==80 and plan["info"]["test_events"]==102400
def digest(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda:f.read(1048576),b''):
            h.update(chunk)
    return h.hexdigest()
with (out/'reference.txt').open('w') as dest:
    for name,sha in sorted(files.items()):
        path=reference/name
        assert '/official-drop/' in name and digest(path)==sha
        print(path,file=dest)
for run in [1000,1002,1004,1006]:
    root=pool/f"run_{run}"
    info=json.loads((root/"production.json").read_text())
    assert info['input']['sha256']==digest(source/f"{run}.hepmc")
    layout=info['layout']
    assert layout['threads']==layout['procs']==1 and info['pool']['all_ok']
    assert layout['first_event']==0 and layout['events_per_proc']==64 and layout['seed']==run
    folder=out/'g4'/root.name
    folder.mkdir()
    origin=root/'production/w000/edm4hep.root'
    (folder/'serial.root').symlink_to(origin)
    (folder/'.done').write_text(digest(origin))
print("validated 80 reference files and four test runs",flush=True)
PY
pids=()
for run in 1000 1002 1004 1006; do
  d="$O/g4/run_$run"
  inimage python3 bench/gpu/shower/serial.py "$d/serial.root" "$d/edm4hep.root" 64 "$input/$run.hepmc" > "$d/serial.log" 2>&1 &
  pids+=($!)
done
for pid in "${pids[@]}"; do wait "$pid"; done
bash bench/gate/reference_chain.sh "$O/g4" "$O/reco" "$O/results" "$O/summaries" "$input" 1000 1002 1004 1006
mapfile -t ref < "$O/reference.txt"
rc=0
"$G5_ANALYSIS_PYTHON" bench/gate/physics_gate.py \
  --ref "${ref[@]}" --test "$O"/summaries/run_*.parquet \
  --subset '1000:0-63,1002:0-63,1004:0-63,1006:0-63' --test-produced-by "$1" \
  --result "$O/gate.json" > "$O/gate.log" 2>&1 || rc=$?
[[ $rc == 0 || $rc == 1 || $rc == 2 || $rc == 4 ]] && test -s "$O/gate.json" || exit 3
echo "$rc" > "$O/verdict"
cat "$O/gate.log"
