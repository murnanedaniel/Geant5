#!/bin/bash
#SBATCH -J g5-p3-gang
#SBATCH -N 1
#SBATCH -C gpu
#SBATCH -A m4958_g
#SBATCH -q debug
#SBATCH --gpus=4
#SBATCH -t 00:29:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-gang-%j.out
set -euo pipefail
ulimit -c 0
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
export G5_GANG_DATA=$1 G5_GANG_SEAL=$2
order=$3
shift 3
[[ $order == first || $order == second ]]
(( $# >= 1 && $# <= 4 ))
declare -A seen
for choice in "$@"; do
  export G5_SETUP_LABEL=$choice G5_GANG=$choice
  case "$choice" in
    original|single) startup=normal ;;
    warm|staged) startup=overlap ;;
    *) exit 2 ;;
  esac
  [[ -z ${seen[$choice]:-} ]] || exit 2
  seen[$choice]=1
  echo "launch $choice $order"
  srun -N1 -n1 -c128 --gpus=4 --cpu-bind=none bash bench/gpu/native/whole.sh "$order" 32 128 63113742-pathasync "$startup" shared early
  if [[ $order == first ]]; then order=second; else order=first; fi
done
