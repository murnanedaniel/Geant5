#!/usr/bin/env python3
"""Verdict of bench/jobs/em_threads_node.sh from the fingerprints and log lines in its result directory. Exit code 0 if every line is as expected."""
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "gate"))
from bitwise import compare, load  # noqa: E402

top = sys.argv[1]
good = True


def say(ok, text):
    global good
    good = good and ok
    print("%-5s %s" % ("ok" if ok else "FAULT", text))


for a, b, want, why in (("ref_1", "ref_n", True, "reference, 1 thread and many"), ("born2_1", "born2_n", True, "born2, 1 thread and many"),
                        ("ref_n", "split_n", True, "plate regions with today's values, many threads"),
                        ("ref_n", "ref_n_lean", True, "lean loop and zero-field driver, reference"), ("born2_n", "born2_n_lean", True, "lean loop and zero-field driver, born2"),
                        ("ref_n", "born2_n", False, "born2 against the reference, has to differ"), ("ref_n", "msc2_n_lean", False, "msc2 against the reference, has to differ")):
    rep = compare(load(os.path.join(top, a + ".json")), load(os.path.join(top, b + ".json")))
    say(rep["identical"] == want, "%s: %s" % (why, "identical" if rep["identical"] else "different"))
logs = {x[:-4]: open(os.path.join(top, x), errors="replace").read() for x in os.listdir(top) if x.endswith(".log")}
models = lambda s: [x.split(" ", 2)[2] for x in re.findall(r"^G5_EM_THREAD (id=\S+ plates=\S+ .*)$", s, re.M)]
ref = set(models(logs["ref_n"]))
say(len(ref) == 1, "reference: one set of scattering models on %d threads" % len(models(logs["ref_n"])))
for x in sorted(logs):
    m, dropped = models(logs[x]), [int(v) for v in re.findall(r"^G5_EM_THREAD_END id=\S+ dropped=(\d+)$", logs[x], re.M)]
    total = [int(v) for v in re.findall(r"stopped_when_made=(\d+)", logs[x])]
    say(len(m) > 0 and (set(m) == ref) == (not x.startswith("msc2")), "%s: models on %d threads, %s the reference" % (x, len(m), "as in" if set(m) == ref else "not as in"))
    if x.startswith("born2"):
        say(len(dropped) == len(m) and min(dropped) > 0 and sum(dropped) == total[0], "%s: %d threads dropped %d electrons, from %d to %d each" % (x, len(dropped), sum(dropped), min(dropped), max(dropped)))
say(not any("G4Exception : g5p" in s for s in logs.values()), "no stop from the plate checks")
print("ALL AS EXPECTED" if good else "FAULT FOUND")
sys.exit(0 if good else 1)
