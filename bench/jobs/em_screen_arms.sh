# Arms of docs/benchmarks/em_settings.md, for em_screen_node.sh and em_physics_node.sh: values for --em-settings of stack/ddsim_golden.py
declare -A arm=(
    [ref]="print" [refb]="print" [split]="ecal_cut=0.7" [own_msc]="msc_type=1,msc_factor=0.04"
    [apply]="apply=1" [apply_small]="apply=1,cut=0.1" [apply_cut1]="apply=1,ecal_cut=1,hcal_cut=3"
    [cut1]="ecal_cut=1,hcal_cut=3" [cut2]="ecal_cut=2,hcal_cut=10" [msc1]="msc_type=1,msc_factor=0.2" [msc2]="msc_type=0"
    [floor1]="emin=0.1" [floor2]="emin=0.3" [born1]="emin=0.1,born=1" [born2]="emin=0.3,born=1" [born2_cut2]="emin=0.3,born=1,ecal_cut=2,hcal_cut=10" [strong]="apply=1,ecal_cut=2,hcal_cut=10,msc_type=0,emin=0.3")
exact=(--late-limit 25.5 --readout-window 25 --slab-walk both --steering-arg=--electron-manager --steering-arg=lean --steering-arg=--zero-field --steering-arg=on)
# Tuning of the drop: limits per calorimeter, see docs/benchmarks/em_settings.md
any() { echo "born_eb=$1,born_ee=$1,born_hb=$2,born_he=$2"; }; deep() { echo "deep_eb=$1,deep_ee=$1,deep_hb=$2,deep_he=$2"; }
arm+=([all03]="$(any 0.3 0.3)" [ecal03]="$(any 0.3 0)" [ecal03_h01]="$(any 0.3 0.1)" [safe03]="$(deep 0.3 0.3)" [safe1]="$(deep 1 1)" [safe3]="$(deep 3 3)"
    [ecal_safe1]="$(deep 1 0)" [ecal03_h_safe1]="$(any 0.3 0),$(deep 0 1)" [ecal_safe3_h_safe03]="$(deep 3 0.3)")
[ -z "${G5_SCREEN_FINISH:-}" ] || exact+=(--steering-arg=--late-finish --steering-arg=hit)   # decision 0011
