#!/usr/bin/env python3
"""Cases of --pin auto in bench.py on a made-up node of 128 cores with two hardware threads each."""
import sys

import bench

bench.cpu_topology = lambda: [[c, c + 128] for c in range(128)]
bench.os.cpu_count = lambda: 256
CASES = [((16, 16), "compact"), ((32, 8), "compact"), ((128, 2), "compact"), ((16, 8), "none"), ((1, 256), "none"),
         ((1, 8), "none"), ((16, 32), "none"), ((256, 1), "none")]
wrong = [(c, bench.resolve_pin(*c, "auto")) for c, want in CASES if bench.resolve_pin(*c, "auto") != want]
wrong += [p for p in ("none", "compact", "compact-mem") if bench.resolve_pin(16, 8, p) != p]
sets = bench.pin_sets(16, 16, bench.resolve_pin(16, 16, "auto"))
if sorted(c for s in sets for c in s) != list(range(256)) or {len(s) for s in sets} != {16}:
    wrong.append("the sets do not cover the node once")
bench.CORE_OFFSET = 8
if bench.resolve_pin(16, 16, "auto") != "none":
    wrong.append("core offset")
bench.CORE_OFFSET = 0
# A process that may use only part of the node: half the cores, and cores with one of their two hardware threads left out
bench.cpu_topology = lambda: [[c, c + 128] for c in range(64)]
if bench.resolve_pin(16, 8, "auto") != "none":
    wrong.append("half the node")
bench.cpu_topology, bench.os.cpu_count = lambda: [[0, 4], [1, 5], [2], [3]], lambda: 6
if bench.resolve_pin(2, 3, "auto") != "none":
    wrong.append("uneven cores")
print("%d cases, wrong: %s" % (len(CASES) + 7, wrong or "none"))
sys.exit(bool(wrong))
