#!/usr/bin/env python3
"""Tests of window_arms.py on the archived results of the window timing, and on copies with one thing wrong."""
import json
import os
import shutil
import sys
import tempfile

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
from window_arms import check_arm, check_combination  # noqa: E402

R = os.path.join(here, "../../results/window-timing-2026-12-10")
ARMS = {"plain": (True, False, None), "window": (True, True, None), "finish": (True, True, "hit")}
cases = []
for job, order in (("62961683", "plain window finish"), ("62961686", "finish window plain")):
    for i, arm in enumerate(order.split(), 1):
        for asked in ARMS:   # the log of one arm passes as this arm only
            cases.append(("%s %s as %s" % (job, arm, asked), check_arm("%s/%s/logs_%d_%s.txt" % (R, job, i, arm), *ARMS[asked]), asked == arm))
finish = R + "/62961683/logs_3_finish.txt"
cases.append(("the other rule", check_arm(finish, True, True, "visit"), False))
cases.append(("stock step loops asked", check_arm(finish, False, True, "hit"), False))


def changed(change):
    with tempfile.TemporaryDirectory() as t:
        shutil.copytree(R + "/combination_62960967", t + "/r")
        change(t + "/r/")
        return check_combination(t + "/r", 1024, "hit")


def edit(name, **new):
    def change(d):
        c = json.load(open(d + name))
        c.update(new)
        json.dump(c, open(d + name, "w"))
    return change


cases += [
    ("archived combination", changed(lambda d: None), True),
    ("control differs", changed(edit("bitwise_limit_stock_limit_exact.json", identical=False, events_differing=3)), False),
    ("control missing", changed(lambda d: os.remove(d + "bitwise_limit_stock_limit_exact.json")), False),
    ("rule comparison empty", changed(lambda d: open(d + "bitwise_limit_exact_rule_exact.json", "w").close()), False),
    ("rule changes nothing", changed(edit("bitwise_limit_exact_rule_exact.json", identical=True, events_differing=0)), False),
    ("fewer events", changed(edit("bitwise_rule_stock_rule_exact.json", events_compared=512)), False),
    ("exact arm with stock step loops", changed(lambda d: shutil.copy(d + "logs_rule_stock.txt", d + "logs_rule_exact.txt")), False),
]
bad = [name for name, wrong, want in cases if (not wrong) != want]
print("%d cases, wrong: %s" % (len(cases), bad or "none"))
sys.exit(1 if bad else 0)
