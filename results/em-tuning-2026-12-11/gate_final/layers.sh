cd /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp9; source env_wgate.sh
P=$PSCRATCH/geant5_wp9; U=$P/login_tmp/layer_union; R=results/window/gate_final/verdict
runs=$(cat /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gate/ref_runs.txt)
for r in $runs; do
    mkdir -p $U/{stock,official,official-drop}/all
    ln -sfn $P/gate_born2/layers_${r}_ref.npz $U/stock/all/$r.npz
    for v in official official-drop; do
        a=$P/gate_final/$v/layers_${r}_cand.npz; b=$P/gate_final_repeat/$v/layers_${r}_cand.npz
        if [ -e $a ] && [ ! -e $b ]; then ln -sfn $a $U/$v/all/$r.npz
        elif [ -e $b ] && [ ! -e $a ] && [ -e $P/gate_final_repeat/$v/$r.same ]; then ln -sfn $b $U/$v/all/$r.npz
        else echo "BAD $v $r"; fi
    done
done
for v in stock official official-drop; do echo "$v $(ls $U/$v/all | wc -l)"; done
l() { for r in $runs; do printf "%s," $U/$1/all/$r.npz; done | sed 's/,$//'; }
c() { $G5_ANALYSIS_PYTHON btune/bench/em_layers.py compare "$(l $2)" "$(l $3)" --json $R/layers_$1.json > $R/layers_$1.txt 2>&1; echo "$1 rc=$?"; }
c drop_alone official official-drop & c drop_against_stock stock official-drop & c official_against_stock stock official & wait
