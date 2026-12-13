#!/bin/bash
# Resume after the shared filesystem blocked a repeat fingerprint. This arm
# takes only fully verified files and runs the same chain and declared gate.
set -eo pipefail
A=$(realpath ..)
W=$(realpath "$A/../..")
O=$A/chain-$SLURM_JOB_ID
prior=$A/chain-${2:?fingerprint job}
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
cp "$prior/reference.txt" "$O/reference.txt"
python3 - "$prior" "$A/local-$2" "$O" "$A/report-$2/manifest.sha256" "$1" <<'PY'
from pathlib import Path
import hashlib,sys,json
prior,local,out,manifest=map(Path,sys.argv[1:5])
known={p:h for h,p in (line.split() for line in manifest.read_text().splitlines())}
for r in (1000,1002,1004,1006):
    src=prior/'g4'/f'run_{r}'
    dst=out/'g4'/src.name
    dst.mkdir()
    clean=src/'edm4hep.root'
    sha=(src/'.done').read_text()
    assert sha==known[f'pool-{sys.argv[5]}/run_{r}/production/w000/edm4hep.root']
    if r==1006:
        copies={Path(p).name:h for h,p in (line.split() for line in (local/'copies.sha256').read_text().splitlines())}
        assert copies['original.root']==sha
        assert copies['single.root']==hashlib.sha256(clean.read_bytes()).hexdigest()
        info=json.loads((local/'identity.json').read_text())
        assert info['identical'] and info['events_compared']==64 and info['collections_compared']==37
        assert info['duplicate_entries']==[64,0] and info['duplicate_copies_differing_by_collection']==[{},{}]
        report=info
    else:
        report=json.loads((src/'edm4hep.json').read_text())
        assert report['identical'] and len(report['indices'])==len(report['events'])==64
    (dst/'edm4hep.json').write_text(json.dumps(report,indent=1))
    (dst/'edm4hep.root').symlink_to(clean)
    (dst/'.done').write_text(sha)
print("all four serial conversions checked")
PY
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
