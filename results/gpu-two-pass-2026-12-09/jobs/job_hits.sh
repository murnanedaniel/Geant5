#!/usr/bin/env bash
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q debug
#SBATCH -N 1
#SBATCH --gpus 4
#SBATCH -t 00:30:00
#SBATCH -J g5-gpu-hits
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/runs/hits_%j.out
# Tracker and muon hits after the end-of-track fix. (1) 256 events, 32 per batch, cells on the device, merged with the first pass, window and truth cut; cost of that chain on a full node.
# (2) the same 256 bank events 16 times with 1 and 32 events per batch: do the hits depend on the batch size?
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5; cd $W
R=$W/runs/hits_$SLURM_JOB_ID; S=/tmp/hits_$SLURM_JOB_ID; O=$PSCRATCH/geant5_wp5/hits_$SLURM_JOB_ID; P0=$PSCRATCH/geant5_wp5/closure256_62940067; mkdir -p $R $S $O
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
export G5_CELER=$W/install/celeritas_cf G5_VG=$W/install/vecgeom2 SMOKE_REPO=$W/Geant5_run SMOKE_PLUGIN=$W/cache/plugin_cf SMOKE_TIMEOUT=420; F=$W/cache/odd_solenoid_rz.covfie
stamp() { echo "$(date +%T) $*"; }
SMOKE_OUT=$S/warm ./smoke.sh warm --gun e- --gun-energy 1 --events 1 --threads 1
C="G5_CELER_IGNORE_ZERO_EDEP=1 G5_CELER_BY_TRACK=Pixel,Strip,Muon G5_CELER_CELLS=1"
lay() {  # tag bank procs threads batches K slots capacity env
  tag=$1 B=$2 P=$3 T=$4 N=$5 K=$6 SL=$7 CAP=$8 X=$9; export SMOKE_OUT=$S/$tag; mkdir -p $R/$tag; pids=""; stamp "start $tag"
  for p in $(seq 0 $((P-1))); do c=$((64/P))
    SMOKE_CPUS=$((p*c))-$((p*c+c-1)),$((64+p*c))-$((64+p*c+c-1)) SMOKE_GPU=$((p%4)) G5_RUN_ENV="G5_CELER_NO_FIELD=1 G5_CELER_GDML=0 G5_CELER_LATE_LIMIT=25.5 G5_CELER_SPLINE=1 $X" \
    ./smoke.sh p$p --em-source $B --em-owner-truth --em-source-per-event $K --em-source-first $((p*N*K)) --gun geantino --events $N --threads $T --seed $((4001+p)) --late-limit 25.5 --ui "'/process/msc/EnergyLimit 10 TeV'" --celeritas --celer-max-tracks $SL --celer-init-capacity $CAP --celer-field-map $F & pids="$pids $!"
  done; wait $pids; python3 Geant5_run/bench/gpu/two_rate.py $K $S/$tag $P $N | tee -a $R/summary.txt
  for p in $(seq 0 $((P-1))); do cp $S/$tag/p$p/bench.json $R/$tag/p$p.json; cp $S/$tag/p$p/ddceler.out.json $R/$tag/p$p.celer.json; gzip -c $S/$tag/p$p/log.txt > $R/$tag/p$p.log.gz; done; }
leak() { ./inimg.sh python3 leak.py $S/$1 $2 $3 $4 $R/$1.npz > $R/leak_$1.log 2>&1 && rm -rf $S/$1; stamp "sums $1 done"; }
lay k32s /tmp/bank4096 4 4 32 32 262144 16777216 "$C"; leak k32s 4 32 32 &
lay k1 /tmp/bank4096 8 8 512 1 131072 4194304 "$C G5_CELER_CELL_BUFFER=2000000"; leak k1 8 512 1 &
# one set of 256 events for the merged comparison
lay k32_256 /tmp/bank256 4 2 2 32 262144 16777216 "$C"; cp -r $S/k32_256 $O/second; for p in 0 1 2 3; do ln -s $P0/first/w00$p/edm4hep.root $O/first_$p.root; done
for p in 0 1 2 3; do cp $P0/first/w00$p/edm4hep.root $S/first_$p.root; done
./inimg.sh bash merge_chain.sh $S $O/k32 $W/cache/merge3/bin/merge_passes $W/cache/window/bin/readout_window $W/cache/calo_truth_cut $S/k32_256 1 > $R/post1.log 2>&1; grep "failed\|chain" $R/post1.log
# best layout with fewer track slots, timing only
for sl in 131072 524288; do lay sl$sl /tmp/bank4096 4 4 16 32 $sl 16777216 "$C"; rm -rf $S/sl$sl; done
wait
./inimg.sh python3 leakcmp.py $R/k1.npz $R/k32s.npz > $R/k1_k32s.txt; ./inimg.sh python3 Geant5/bench/celeritas/compare_sums.py $P0/out/merged $O/k32 > $R/against_merged.txt 2>&1
stamp done
