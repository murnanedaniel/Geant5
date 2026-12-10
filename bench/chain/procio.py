#!/usr/bin/env python3
"""Sample /proc/<pid>/io and /proc/<pid>/stat of the user's processes whose command line matches a pattern, and
keep the last values of every process, so that processes that exit are counted too.

    procio.py <out.json> <pattern> [<pattern> ...]      (stops on SIGTERM or SIGINT and writes the file)

Per process: command line, rchar/wchar (bytes through read/write calls), syscr/syscw (call counts),
read_bytes/write_bytes (bytes the storage layer saw), utime/stime (seconds). Host python is 3.6: keep it 3.6-clean.
"""
import json
import os
import signal
import sys
import time

out, pats = sys.argv[1], sys.argv[2:]
uid = os.getuid()
hz = os.sysconf("SC_CLK_TCK")
seen = {}
stop = []
signal.signal(signal.SIGTERM, lambda *a: stop.append(1))
signal.signal(signal.SIGINT, lambda *a: stop.append(1))


def sample():
    for p in os.listdir("/proc"):
        if not p.isdigit():
            continue
        try:
            if int(p) == os.getpid() or os.stat("/proc/" + p).st_uid != uid:
                continue
            cmd = open("/proc/%s/cmdline" % p, "rb").read().replace(b"\0", b" ").decode(errors="replace").strip()
            if not any(x in cmd for x in pats):
                continue
            io = {}
            for line in open("/proc/%s/io" % p):
                k, v = line.split(":")
                io[k] = int(v)
            st = open("/proc/%s/stat" % p).read().rsplit(")", 1)[1].split()
            io["utime_s"] = int(st[11]) / float(hz)
            io["stime_s"] = int(st[12]) / float(hz)
            io["cmd"] = cmd[:300]
            io["t"] = time.time()
            seen[p] = io
        except (OSError, ValueError, IndexError):
            pass


while not stop:
    sample()
    time.sleep(2)
sample()
json.dump(seen, open(out, "w"), indent=0)
