"""two_rate.py <K> <dir with proc dirs>: node-ms per physics event, steady, from the cycles after each thread's first event"""
import json,glob,sys
K=int(sys.argv[1]); rate=0; cpu=0; n=0; loops=[]; ok=0; fs=sorted(glob.glob(sys.argv[2]+'/p*/bench.json'))
for f in fs:
    b=json.load(open(f)); ev=b['events']; later=[e for e in ev if e['cycle_wall_s']!=e['wall_s']]
    th=len(ev)-len(later)
    if later: rate+=K*th*len(later)/sum(e['cycle_wall_s'] for e in later); ok+=1
    cpu+=b['event_loop_process_cpu_s']; n+=K*len(ev); loops.append(b['event_loop_wall_s'])
print(sys.argv[2].split('/')[-1],'procs',ok,'/',len(fs),'events',n,'node-ms/event steady %.1f'%(1e3/rate if rate else -1),'by longest loop %.1f'%(1e3*max(loops)/n),'cpu-s/event %.2f'%(cpu/n),'loops',[round(x) for x in loops][:8])
