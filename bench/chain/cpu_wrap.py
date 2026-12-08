#!/usr/bin/env python3
"""Run a command and write its wall time and the CPU time of its children to a JSON file.
   cpu_wrap.py <out.json> <command...>"""
import json, resource, subprocess, sys, time
t0 = time.time()
rc = subprocess.call(sys.argv[2:])
t1 = time.time()
r = resource.getrusage(resource.RUSAGE_CHILDREN)
json.dump({"rc": rc, "start": t0, "end": t1, "wall_s": t1 - t0, "user_s": r.ru_utime, "sys_s": r.ru_stime,
           "maxrss_kb": r.ru_maxrss}, open(sys.argv[1], "w"))
sys.exit(rc)
