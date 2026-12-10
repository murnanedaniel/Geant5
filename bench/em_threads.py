#!/usr/bin/env python3
"""Verdict of bench/jobs/em_threads_node.sh from the fingerprints and log lines in its result directory. Exit code 0 if every line is as expected."""
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "gate"))
from bitwise import compare, load  # noqa: E402

top, many = sys.argv[1], int(sys.argv[2])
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


def control(text):
    """What msc2 does to the text of the reference, for e- and e+ in the steel of the HCal and nowhere else: one Urban model with step limit type 0.
    It was meant to act below 100 MeV only. Geant4 uses it above that too, in place of WentzelVI (found with this check, docs/benchmarks/em_settings.md)."""
    out, found = [], 0
    for item in text.split():
        if item.startswith(("e-:HCal/Steel235=", "e+:HCal/Steel235=")):
            first, rest = item.split(";", 1)
            assert "=from0.01:UrbanMsc,type=1," in first and rest.startswith("from101:"), item
            found += 1
            item = first.replace(",type=1,", ",type=0,")
        out.append(item)
    assert found == 2, "the steel of the HCal is not in the report for both charges"
    return " ".join(out)


logs = {x[:-4]: open(os.path.join(top, x), errors="replace").read() for x in os.listdir(top) if x.endswith(".log")}
models = lambda s: [x.split(" ", 2)[2] for x in re.findall(r"^G5_EM_THREAD (id=\S+ plates=\S+ .*)$", s, re.M)]
ref = set(models(logs["ref_n"]))
say(len(ref) == 1, "reference: one set of scattering models on %d threads" % len(models(logs["ref_n"])))
for x in sorted(logs):
    m, dropped = models(logs[x]), [int(v) for v in re.findall(r"^G5_EM_THREAD_END id=\S+ dropped=(\d+)$", logs[x], re.M)]
    total = [int(v) for v in re.findall(r"stopped_when_made=(\d+)", logs[x])]
    ids = sorted(int(v) for v in re.findall(r"^G5_EM_THREAD id=(\S+) ", logs[x], re.M))
    n = 1 if x.endswith("_1") else many
    say(ids == (list(range(n)) if n > 1 else [-1]), "%s: report of every thread, %d" % (x, n))
    want = {control(t) for t in ref} if x.startswith("msc2") else ref
    say(set(m) == want, "%s: on every thread, charge, calorimeter, material and energy the models %s" % (x, "of the reference, but one Urban model with type 0 in the HCal steel" if x.startswith("msc2") else "of the reference"))
    if x.startswith("born2"):
        ends = sorted(int(v) for v in re.findall(r"^G5_EM_THREAD_END id=(\S+) ", logs[x], re.M))
        say(ends == ids and len(dropped) == len(m) and min(dropped) > 0 and sum(dropped) == total[0], "%s: %d threads dropped %d electrons, from %d to %d each" % (x, len(dropped), sum(dropped), min(dropped), max(dropped)))
drops = [re.findall(r"stopped_when_made=(\d+)", logs[x]) for x in ("born2_1", "born2_n", "born2_n_lean")]
say(drops[0] == drops[1] == drops[2] and len(drops[0]) == 1, "electrons dropped with 1 thread, many, and many with the lean loop: %s" % drops)
say(not any("G4Exception : g5p" in s for s in logs.values()), "no stop from the plate checks")
print("ALL AS EXPECTED" if good else "FAULT FOUND")
sys.exit(0 if good else 1)
