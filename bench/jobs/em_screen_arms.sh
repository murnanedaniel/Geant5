# Arms of docs/benchmarks/em_settings.md, for em_screen_node.sh and em_physics_node.sh: values for --em-settings of stack/ddsim_golden.py
declare -A arm=(
    [ref]="print" [refb]="print" [split]="ecal_cut=0.7" [own_msc]="msc_type=1,msc_factor=0.04"
    [apply]="apply=1" [apply_small]="apply=1,cut=0.1" [apply_cut1]="apply=1,ecal_cut=1,hcal_cut=3"
    [cut1]="ecal_cut=1,hcal_cut=3" [cut2]="ecal_cut=2,hcal_cut=10" [msc1]="msc_type=1,msc_factor=0.2" [msc2]="msc_type=0"
    [floor1]="emin=0.1" [floor2]="emin=0.3" [born1]="emin=0.1,born=1" [born2]="emin=0.3,born=1" [born2_cut2]="emin=0.3,born=1,ecal_cut=2,hcal_cut=10" [strong]="apply=1,ecal_cut=2,hcal_cut=10,msc_type=0,emin=0.3")
exact=(--late-limit 25.5 --readout-window 25 --slab-walk both --steering-arg=--electron-manager --steering-arg=lean --steering-arg=--zero-field --steering-arg=on)
