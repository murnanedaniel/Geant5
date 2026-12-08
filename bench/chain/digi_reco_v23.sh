#!/usr/bin/env bash
# Digitisation and ACTS tracking (ColliderML-Production scripts/simulation/digi_and_reco.py, v23
# configuration) on the EDM4hep outputs of one benchmark pool, all runs at once on one node.
#
#   bench/chain/digi_reco_v23.sh <pool dir with */edm4hep.root> <work dir> <events per run> <result json>
#
# Environment (site paths of the ColliderML-Production checkout and image):
#   G5_CML_REPO    ColliderML-Production checkout at the v23 rehearsal commit (8e27d4c)
#   G5_CML_IMAGE   the v23 sim image tag (localhost/colliderml/sw:pr-8-vtxlinks-20261121b)
#   G5_CML_SETUP   the in-container environment script of the v23 production
#   G5_CML_MOUNTS  colon-separated host directories to mount at the same path
# One run per worker of the pool, 16 threads each, as in the v23 rehearsal (16 runs per node).
# The result has the wall time from the first container start to the last exit, the CPU time of
# every run (children of the run's Python process) and ACTS's own per-algorithm timing.csv.
set -uo pipefail
pool="${1:?pool dir}"; work="${2:?work dir}"; events="${3:?events per run}"; result="${4:?result json}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
: "${G5_CML_REPO:?}" "${G5_CML_IMAGE:?}" "${G5_CML_SETUP:?}"
threads="${G5_CML_THREADS:-16}"
mkdir -p "$work"
cfg="$work/digitization_config.yaml"
sed "s|@OUT@|$work|; s|@EVENTS@|$events|; s|^threads: .*|threads: $threads|" "$here/v23_digitization_config.yaml" > "$cfg"
mounts=()
IFS=':' read -r -a extra <<< "${G5_CML_MOUNTS:-}"
for m in "${extra[@]}" "$work" "$pool" "$here"; do [ -n "$m" ] && mounts+=(-v "$m:$m"); done
inputs=($(ls "$pool"/*/edm4hep.root | sort))
t0=$(date +%s.%N)
pids=()
for i in "${!inputs[@]}"; do
    run="$work/runs/$i"; mkdir -p "$run"
    podman-hpc run --rm "${mounts[@]}" --entrypoint /bin/bash "$G5_CML_IMAGE" -c "
        source $G5_CML_SETUP >/dev/null 2>&1
        [ -f /opt/acts-arrow/setup.sh ] && source /opt/acts-arrow/setup.sh
        [ -f /opt/odd-install/bin/this_odd.sh ] && source /opt/odd-install/bin/this_odd.sh
        cd $G5_CML_REPO/scripts/simulation
        python3 $here/cpu_wrap.py $run/cpu.json python3 digi_and_reco.py --config $cfg --output $work/runs \
            --output-subdir $i --seed ttbar_v23_run$i --input-file ${inputs[$i]}
    " > "$run/log.txt" 2>&1 &
    pids+=($!)
done
rcs=()
for p in "${pids[@]}"; do wait "$p"; rcs+=($?); done
t1=$(date +%s.%N)
python3 "$here/digi_summary.py" --work "$work" --pool "$pool" --events "$events" --threads "$threads" \
    --t0 "$t0" --t1 "$t1" --rcs "${rcs[*]}" --image "$G5_CML_IMAGE" --repo "$G5_CML_REPO" --result "$result"
