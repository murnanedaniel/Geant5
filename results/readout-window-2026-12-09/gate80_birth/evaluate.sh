#!/usr/bin/env bash
# eval_birth2.sh <job>: the 80-run gate with the truth rule of decision 0010, from per-event particle counts
source /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp6/env_rw.sh; R=$G5_WORK/wp6/Geant5_rw; J=$G5_WORK/wp6/runs/window/$1; old=$G5_WORK/wp6/runs/window/62936784/gate
mkdir -p $J/eval/ref $J/eval/cand
$G5_ANALYSIS_PYTHON - $J $old $G5_WORK/wp6/runs/window/62944037/gate $G5_WORK/gate/ref_runs.txt $G5_WORK/wp6/runs/window/$2 <<'P'
import sys, json, os, numpy as np, pandas as pd
J, old, first, rf, J3 = sys.argv[1:]; runs = [int(x) for x in open(rf)]
tot = {}; arch = {}; off = {}
for a in ('ref', 'cand'):
    ok = 0; dig = []
    for r in runs:
        d = J3 if a == 'cand' and r < 1016 else J   # the original files of the gate, not the repeats
        c = {t: json.load(open(f'{d}/count/{a}_{t}_{r}.json')) for t in ('birth', 'keep-rule')}
        s = pd.read_parquet(f'{old}/summaries_{a}/run_{r}.parquet').sort_values('event_id').reset_index(drop=True)
        assert len(s) == 1280
        # The table leaves out generator particles that the simulation did not take over: the same ones in both samples,
        # whatever the truth rule. Equal numbers for the same generator event show that the events are aligned.
        left = np.array(c['keep-rule']['particles_per_event']) - s.particles.to_numpy()
        off.setdefault(r, {})[a] = pd.Series(left, index=s.gen_event).sort_index()
        ok += 1
        for t in c:
            assert c[t]['window_ns'] == 25 and c[t]['keep_rule'] == (t == 'keep-rule') and c[t]['events'] == 1280
            x = tot.setdefault((a, t), {})
            for k, v in c[t].items():
                if isinstance(v, int) and not isinstance(v, bool): x[k] = x.get(k, 0) + v
            arch.setdefault(a, {}).setdefault(t, {})[str(r)] = {k: v for k, v in c[t].items() if k != 'particles_per_event'}
        s['particles'] += np.array(c['birth']['particles_per_event']) - np.array(c['keep-rule']['particles_per_event'])
        s.to_parquet(f'{J}/eval/{a}/run_{r}.parquet', index=False)
        for d in (f'{J}/gate/summaries_{a}', f'{first}/summaries_{a}'):
            f = f'{d}/run_{r}.parquet'
            if os.path.exists(f):
                q = pd.read_parquet(f).sort_values('gen_event').reset_index(drop=True); z = s.sort_values('gen_event').reset_index(drop=True)
                dig.append((r, [k for k in q if k != 'event_id' and not np.array_equal(q[k].to_numpy(), z[k].to_numpy())]))
    print(a, 'counted', ok, 'runs; digitised again with the birth rule, columns that differ from the substituted summary:', dig)
print('generator particles left out, equal in both samples event by event:', sum(x['ref'].equals(x['cand']) for x in off.values()), 'runs of', len(off), '| per event', np.mean([x['ref'].mean() for x in off.values()]))
json.dump(arch, open(f'{J}/eval/window_counters.json', 'w'), indent=0)
for k, x in tot.items():
    print(k, {c: x[c] for c in ('hits_relinked', 'hits_of_late_particles', 'hits_with_several_ancestors', 'hits_owner_changed', 'particles_reattached')},
          {c: round(x[c] / x['events'], 2) for c in ('particles_in', 'particles_out', 'particles_late', 'particles_unsupported', 'tracker_hits_out')})
P
sub=$(for r in $(cat $G5_WORK/gate/ref_runs.txt); do printf "%s:0-1279," $r; done)
$G5_ANALYSIS_PYTHON $R/bench/gate/physics_gate.py --ref $J/eval/ref --test $J/eval/cand --subset ${sub%,} --test-produced-by "job 62936784, 25.5 ns limit on the full stack, truth rule birth from job $1" --result $J/eval/gate.json > $J/eval/gate.txt 2>&1; echo "gate rc=$?"
grep -i " fail\|^particles\|invalid" $J/eval/gate.txt; tail -n 4 $J/eval/gate.txt
