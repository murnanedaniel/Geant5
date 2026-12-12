#!/bin/bash
set -euo pipefail
A=$(realpath ..)
D=$PWD/bench/gpu/shower
label=${1:?label}
export G5_LINK_LABEL=$label G5_DEVICE_JOB=63091577
bash "$D/live_build.sh" "$A"
export G5_HOST_LIBRARY=$A/host-63090919-check1/host.so
bash "$D/pool.sh" check "$SLURM_JOB_ID-$label" "$label"
