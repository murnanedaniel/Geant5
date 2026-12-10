#!/usr/bin/env python3
"""Tests of limit_check.py: each way a candidate or a reference can be the wrong sample has to fail."""
import contextlib, io, json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import limit_check

GOOD = "G5_WINDOW limit_ns=25.5 actions=64 stopped=9 born_late=3\nG5_DDSIM_DONE rc=0 x\n"
OFF = "G5_DDSIM_DONE rc=0 x\n"


def run(cand=GOOD, ref=OFF, cand_out=999, ref_out=920, extra=(), cset={}, rset={}):
    with tempfile.TemporaryDirectory() as t, contextlib.redirect_stdout(io.StringIO()):
        for arm, log, out, change in (("cand", cand, cand_out, cset), ("ref", ref, ref_out, rset)):
            os.makedirs("%s/%s_g4/run_1000" % (t, arm)), os.makedirs("%s/%s/0" % (t, arm))
            open("%s/%s_g4/run_1000/ddsim.log" % (t, arm), "w").write(log)
            d = {"tracker_hits_in": 1000, "tracker_hits_out": out, "particles_in": 100, "particles_late": 1, "window_ns": 25.0, "keep_rule": False, **change}
            json.dump({k: v for k, v in d.items() if v is not None}, open("%s/%s/0/window.json" % (t, arm), "w"))
        return limit_check.main(["--limit", "25.5", "--cand-g4", t + "/cand_g4", "--ref-g4", t + "/ref_g4", "--cand-chain",
                                 t + "/cand", "--ref-chain", t + "/ref", "--window", "25", "--truth", "birth", "--runs", "1000", *extra])


assert run() == 0
assert run(cand=OFF) == 1                                             # the option never reached the container
assert run(cand="G5_WINDOW off\n" + OFF) == 1
assert run(cand=GOOD.replace("25.5", "50")) == 1                      # another limit
assert run(cand=GOOD.replace("stopped=9", "stopped=0")) == 1          # on, but nothing stopped
assert run(cand_out=920) == 1                                         # the log says on, the output does not
assert run(ref=GOOD) == 1                                             # the limit was on in the reference
assert run(ref_out=999) == 1
assert run(cand=OFF, extra=["--no-log-line"]) == 0
assert run(cand=OFF, cand_out=920, extra=["--no-log-line"]) == 1      # the plain build as a candidate still fails
for arm in ("cset", "rset"):                                          # another window or truth rule, in either sample
    assert run(**{arm: {"window_ns": 50.0}}) == 1
    assert run(**{arm: {"keep_rule": True}}) == 1
    assert run(**{arm: {"window_ns": None}}) == 1
    assert run(**{arm: {"keep_rule": None}}) == 1
assert run(cset={"keep_rule": True}, rset={"keep_rule": True}) == 1   # equal, but not the rule asked for
print("limit_check: 19 tests pass")
