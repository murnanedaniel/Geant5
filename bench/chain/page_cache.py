#!/usr/bin/env python3
"""Fill or drop the node's page cache for the files of run directories (no privileges needed).

    page_cache.py drop <dir>...    write dirty pages back and release the cached pages of every file
    page_cache.py fill <file>...   read these files, 64 at a time, until about 8 GiB of memory are free (the file
                                   system client may limit its cache to less, see the printed sizes)
Symbolic links to files are followed, as the stages follow them.
"""
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor


def meminfo():
    m = {l.split(":")[0]: int(l.split()[1]) / 2 ** 20 for l in open("/proc/meminfo")}
    return "free %.0f GiB, page cache %.0f GiB" % (m["MemFree"], m["Cached"])


def drop(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
    finally:
        os.close(fd)


def free_gib():
    return next(int(l.split()[1]) / 2 ** 20 for l in open("/proc/meminfo") if l.startswith("MemFree"))


def fill(path):
    with open(path, "rb", buffering=0) as f:
        while free_gib() > 8 and f.read(1 << 26):
            pass


def main():
    act = {"drop": drop, "fill": fill}[sys.argv[1]]
    files = [a for a in sys.argv[2:] if os.path.isfile(a)]
    files += [os.path.join(p, f) for d in sys.argv[2:] for p, _, fs in os.walk(d, followlinks=True) for f in fs]
    files = [f for f in files if os.path.isfile(f)]
    t, before = time.time(), meminfo()
    with ThreadPoolExecutor(64) as ex:
        list(ex.map(act, files))
    print("page cache %s: %d files in %.1f s; before: %s; after: %s" % (sys.argv[1], len(files), time.time() - t,
                                                                      before, meminfo()), flush=True)


if __name__ == "__main__":
    main()
