#!/usr/bin/env bash
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q debug
#SBATCH -N 1
#SBATCH --gpus 4
#SBATCH -t 00:30:00
#SBATCH -J g5-gpu-field
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/runs/field_%j.out
# Second pass with and without the magnetic field, element order fix in both: tracker hits from particles that leave the calorimeters, and the cost.
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5; cd $W
R=$W/runs/field_$SLURM_JOB_ID; S=/tmp/field_$SLURM_JOB_ID; O=$PSCRATCH/geant5_wp5/field_$SLURM_JOB_ID; P0=$PSCRATCH/geant5_wp5/closure256_62940067; mkdir -p $R $S $O
cp $P0/bank_new /tmp/bank256; for w in 0 1 2 3; do cp $P0/first/w00$w/edm4hep.root $S/first_$w.root; done
python3 - <<'X'
import numpy as np
b = np.fromfile("/tmp/bank256", "u1"); n = int(b[:8].view("i8")[0]); off = b[8:8 * (n + 2)].view("i8"); rec = b[8 * (n + 2):]; M = 16
new = np.concatenate([off[:-1] + m * off[-1] for m in range(M)] + [[M * off[-1]]]).astype("i8")
with open("/tmp/bank4096", "wb") as f:
    np.array([n * M], "i8").tofile(f); new.tofile(f)
    for m in range(M): rec.tofile(f)
print("bank", n * M, "events", new[-1], "particles")
X
export G5_CELER=$W/install/celeritas_cg G5_VG=$W/install/vecgeom2 SMOKE_REPO=$W/Geant5_run SMOKE_PLUGIN=$W/cache/plugin_cg SMOKE_TIMEOUT=420; F=$W/cache/odd_solenoid_rz.covfie
stamp() { echo "$(date +%T) $*"; }
SMOKE_OUT=$S/warm ./smoke.sh warm --gun e- --gun-energy 1 --events 1 --threads 1
C="G5_CELER_IGNORE_ZERO_EDEP=1 G5_CELER_BY_TRACK=Pixel,Strip,Muon G5_CELER_CELLS=1"
lay() { local N  # tag bank procs threads batches K slots capacity env
  tag=$1 B=$2 P=$3 T=$4; N=$5 K=$6 SL=$7 CAP=$8 X=$9; export SMOKE_OUT=$S/$tag; mkdir -p $R/$tag; pids=""; stamp "start $tag"
  for p in $(seq 0 $((P-1))); do c=$((64/P))
    SMOKE_CPUS=$((p*c))-$((p*c+c-1)),$((64+p*c))-$((64+p*c+c-1)) SMOKE_GPU=$((p%4)) G5_RUN_ENV="G5_CELER_GDML=0 G5_CELER_LATE_LIMIT=25.5 G5_CELER_SPLINE=1 $X" \
    ./smoke.sh p$p --em-source $B --em-owner-truth --em-source-per-event $K --em-source-first $((p*N*K)) --gun geantino --events $N --threads $T --seed $((4001+p)) --late-limit 25.5 --ui "'/process/msc/EnergyLimit 10 TeV'" --celeritas --celer-max-tracks $SL --celer-init-capacity $CAP --celer-field-map $F & pids="$pids $!"
  done; wait $pids; python3 Geant5_run/bench/gpu/two_rate.py $K $S/$tag $P $N | tee -a $R/summary.txt
  for p in $(seq 0 $((P-1))); do cp $S/$tag/p$p/bench.json $R/$tag/p$p.json; cp $S/$tag/p$p/ddceler.out.json $R/$tag/p$p.celer.json; gzip -c $S/$tag/p$p/log.txt > $R/$tag/p$p.log.gz; done; }
leak() { ./inimg.sh python3 leak.py $S/$1 $2 $3 $4 $R/$1.npz > $R/leak_$1.log 2>&1 && rm -rf $S/$1; stamp "sums $1 done"; }
N="G5_CELER_NO_FIELD=1"
lay off /tmp/bank4096 4 4 32 32 262144 16777216 "$C $N"; leak off 4 32 32 &
lay on /tmp/bank4096 4 4 32 32 262144 16777216 "$C"; leak on 4 32 32 &
for v in on off; do x="$C"; [ $v = off ] && x="$C $N"; lay ${v}256 /tmp/bank256 4 2 2 32 262144 16777216 "$x"
  ./inimg.sh bash merge_chain.sh $S $O/$v $W/cache/merge4/bin/merge_passes $W/cache/window/bin/readout_window $W/cache/calo_truth_cut $S/${v}256 1 > $R/post_$v.log 2>&1; grep "failed\|chain" $R/post_$v.log; done
wait
./inimg.sh python3 leakcmp.py $R/off.npz $R/on.npz > $R/off_on.txt
for v in on off; do ./inimg.sh python3 Geant5/bench/celeritas/compare_sums.py $P0/out/merged $O/$v > $R/against_split_$v.txt 2>&1; ./inimg.sh python3 Geant5/bench/celeritas/compare_sums.py $P0/out/ref $O/$v > $R/against_unsplit_$v.txt 2>&1; done
./inimg.sh python3 Geant5/bench/celeritas/compare_sums.py $P0/out/ref $P0/out/merged > $R/split_unsplit.txt 2>&1
stamp done
