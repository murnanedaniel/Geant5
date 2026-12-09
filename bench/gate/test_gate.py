#!/usr/bin/env python3
"""Tests of the physics gate tools on small made-up samples. Run with: python3 bench/gate/test_gate.py

Needs numpy, pandas and pyarrow. Every test is a function test_*; the script ends with code 1 if one fails.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import event_summary  # noqa: E402
import gen_event_summary  # noqa: E402
import physics_gate as pg  # noqa: E402

TMP = tempfile.mkdtemp(prefix="g5_gate_test_")
N = 400
L = 0.001


def gate(*args, result=None):
    cmd = [sys.executable, os.path.join(HERE, "physics_gate.py")] + [str(a) for a in args]
    if result:
        cmd += ["--result", result]
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def path(name):
    return os.path.join(TMP, name)


def downstream(seed=1, run=1000, gen_file="a" * 16, n=N):
    rng = np.random.default_rng(seed)
    d = {"run": run, "event_id": np.arange(n), "gen_event": np.arange(n), "gen_file": gen_file}
    for c in pg.DOWNSTREAM:
        d[c] = rng.poisson(200, n).astype(float) + 50
    for k in ("d0", "z0", "phi", "theta", "qop_rel"):
        d["res_abs_" + k] = rng.uniform(1, 2, n)
        d["res_sum_" + k] = rng.normal(0, 0.1, n)
    return pd.DataFrame(d)


def write(df, name):
    df.to_parquet(path(name), index=False)
    return path(name)


def shifted(ref, column, delta, se):
    """A test sample equal to ref but for one column, whose relative shift is delta with standard error se."""
    z = np.random.default_rng(7).normal(size=len(ref))
    z = (z - z.mean()) / z.std(ddof=1)
    t = ref.copy()
    t[column] = ref[column] * (1 + delta) + ref[column].mean() * se * np.sqrt(len(ref)) * z
    return t


def generator(seed, runs=4, n=500, first_run=0):
    rng = np.random.default_rng(seed)
    out = []
    for r in range(runs):
        w = rng.choice([1.0, 1.0, 1.0, -1.0], n)
        d = {"run": first_run + r, "event": np.arange(n), "w": w}
        for q in pg.GENERATION:
            d["w_" + q] = w * rng.poisson(30, n)
        out.append(pd.DataFrame(d))
    return pd.concat(out, ignore_index=True)


SUB = "1000:0-%d" % (N - 1)
REF = write(downstream(), "ref.parquet")
EXTRA = ["--extra", "cross_section_per_run:0.001:0.005", "--extra", "merging_survival_per_run:0.0:0.002"]
GREF = write(generator(1), "gref.parquet")
GTEST = write(generator(2, first_run=100), "gtest.parquet")
GEN = ["--weighted", "--expect-ref-events", 2000, "--expect-test-events", 2000, "--expect-ref-runs", 4,
       "--expect-test-runs", 4]


def test_nominal_fail_and_family():
    ref = downstream()
    # 2.5 standard errors beyond the limit: a fail, which does not stand over 66 quantities
    t = write(shifted(ref, "tracks", L + 2.5 * 0.0002, 0.0002), "t_nominal.parquet")
    rc, out = gate("--ref", REF, "--test", t, "--subset", SUB, result=path("full.json"))
    assert rc == 4, out
    # the same measurement selected alone: same family, same statement, never exit code 1 or 0
    rc, out = gate("--ref", REF, "--test", t, "--subset", SUB, "--only", "tracks", result=path("only.json"))
    assert rc == 4, out
    a, b = json.load(open(path("full.json"))), json.load(open(path("only.json")))
    assert a["info"]["familywise_z"] == b["info"]["familywise_z"]
    assert not b["quantities"][0]["fail_stands_familywise"]
    # 6 standard errors beyond the limit stands
    t = write(shifted(ref, "tracks", L + 6 * 0.0002, 0.0002), "t_stands.parquet")
    assert gate("--ref", REF, "--test", t, "--subset", SUB)[0] == 1
    assert gate("--ref", REF, "--test", t, "--subset", SUB, "--only", "tracks")[0] == 1


def test_pass_and_only_is_not_a_pass():
    t = write(shifted(downstream(), "tracks", 0.0001, 0.0001), "t_pass.parquet")
    assert gate("--ref", REF, "--test", t, "--subset", SUB)[0] == 0
    assert gate("--ref", REF, "--test", t, "--subset", SUB, "--only", "tracks")[0] == 2


def test_unresolved():
    t = write(shifted(downstream(), "tracks", 0.00099, 0.0004), "t_unres.parquet")
    assert gate("--ref", REF, "--test", t, "--subset", SUB)[0] == 2


def test_reference_given_as_test():
    copy = path("ref_copy.parquet")
    shutil.copy(REF, copy)
    rc, out = gate("--ref", REF, "--test", copy, "--subset", SUB)
    assert rc == 3 and "--test-produced-by" in out, out
    # the reference file itself, with or without a stated origin
    for extra in ([], ["--test-produced-by", "job 123"]):
        rc, out = gate("--ref", REF, "--test", REF, "--subset", SUB, *extra)
        assert rc == 3 and "its own test" in out, out
    link = path("ref_link.parquet")
    os.symlink(REF, link)
    rc, out = gate("--ref", REF, "--test", link, "--subset", SUB, "--test-produced-by", "job 123")
    assert rc == 3 and "its own test" in out, out
    # same values in a file with other bytes
    other = path("ref_other_bytes.parquet")
    downstream().to_parquet(other, index=False, compression="gzip")
    rc, out = gate("--ref", REF, "--test", other, "--subset", SUB)
    assert rc == 3 and "--test-produced-by" in out, out
    # the generator reference under other bytes, as an unpaired test
    generator(1).to_parquet(path("g_other.parquet"), index=False, compression="gzip")
    rc, out = gate("--ref", GREF, "--test", path("g_other.parquet"), *GEN)
    assert rc == 3 and "same events and values" in out, out


def test_identical_values_from_another_production():
    other = path("ref_rerun.parquet")
    downstream().to_parquet(other, index=False, compression="gzip")
    rc, out = gate("--ref", REF, "--test", other, "--subset", SUB, "--test-produced-by", "job 123",
                   result=path("ident.json"))
    d = json.load(open(path("ident.json")))
    assert rc == 0 and d["info"]["all_identical"] is True and d["info"]["identical"] == 66, out
    assert d["info"]["test_produced_by"] == "job 123"
    assert all(q["verdict"] == "identical" for q in d["quantities"]) and len(d["quantities"]) == 66
    # another production written as the same bytes: identical with a stated origin, refused without
    same = path("ref_same_bytes.parquet")
    shutil.copy(REF, same)
    rc, out = gate("--ref", REF, "--test", same, "--subset", SUB, "--test-produced-by", "job 124",
                   result=path("ident2.json"))
    d = json.load(open(path("ident2.json")))
    assert rc == 0 and d["info"]["all_identical"] is True and d["info"]["test_produced_by"] == "job 124", out
    assert list(d["info"]["test_files_sha256"].values()) == list(d["info"]["reference_files_sha256"].values())
    assert gate("--ref", REF, "--test", same, "--subset", SUB)[0] == 3
    # one value differs: an ordinary verdict, not identical
    t = downstream()
    t.loc[0, "tracks"] += 1
    rc, out = gate("--ref", REF, "--test", write(t, "t_onediff.parquet"), "--subset", SUB,
                   "--test-produced-by", "job 123", result=path("onediff.json"))
    d = json.load(open(path("onediff.json")))["info"]
    assert d["all_identical"] is False and d["identical"] == 0, out


def test_non_numeric_column_is_refused():
    # twice the reference, stored as text: must not hide behind an "identical" of the other columns
    t = downstream()
    t["tracker_simhits"] = (2 * t["tracker_simhits"]).astype(int).astype(str)
    rc, out = gate("--ref", REF, "--test", write(t, "t_text.parquet"), "--subset", SUB, "--test-produced-by", "job 1")
    assert rc == 3 and "not numbers" in out, out


def test_identity_is_decided_before_averaging():
    ref = downstream()
    lo, hi = ref.copy(), ref.copy()
    lo["tracks"] -= 1
    hi["tracks"] += 1
    rc, out = gate("--ref", REF, "--test", write(lo, "rep_lo.parquet"), write(hi, "rep_hi.parquet"), "--subset", SUB,
                   "--average-test-replicas", "--test-produced-by", "job 1", result=path("avg.json"))
    d = json.load(open(path("avg.json")))
    assert d["info"]["all_identical"] is False and d["info"]["identical"] == 0, out
    assert all(q["verdict"] != "identical" for q in d["quantities"])
    # two replicas that both equal the reference, from another production: identical
    a_, b_ = path("rep_same1.parquet"), path("rep_same2.parquet")
    ref.to_parquet(a_, index=False, compression="gzip")
    ref.to_parquet(b_, index=False, compression="zstd")
    rc, out = gate("--ref", REF, "--test", a_, b_, "--subset", SUB, "--average-test-replicas",
                   "--test-produced-by", "job 1", result=path("avg2.json"))
    assert rc == 0 and json.load(open(path("avg2.json")))["info"]["all_identical"] is True, out


def test_same_bytes_twice_as_test_replicas():
    b = path("ref_bytes_b.parquet")
    shutil.copy(REF, b)
    c = path("ref_bytes_c.parquet")
    shutil.copy(REF, c)
    for files in ((b, b), (b, c)):
        rc, out = gate("--ref", REF, "--test", *files, "--subset", SUB, "--average-test-replicas",
                       "--test-produced-by", "job 1")
        assert rc == 3 and "given once" in out, out


def test_column_reordered_copy_of_the_reference():
    g = generator(1)
    cols = list(g.columns)
    cols[3], cols[4] = cols[4], cols[3]
    g[cols].to_parquet(path("g_reordered.parquet"), index=False)
    rc, out = gate("--ref", GREF, "--test", path("g_reordered.parquet"), *GEN, "--mode", "generation", *EXTRA)
    assert rc == 3 and "same events and values" in out, out


def test_small_alpha():
    t = write(shifted(downstream(), "tracks", 0.0001, 0.0001), "t_alpha.parquet")
    rc, out = gate("--ref", REF, "--test", t, "--subset", SUB, "--alpha", "1e-15")
    assert rc == 0, out
    assert gate("--ref", REF, "--test", t, "--subset", SUB, "--alpha", "1e-320")[0] in (0, 3)
    assert gate("--ref", REF, "--test", t, "--subset", SUB, "--alpha", "0")[0] == 3


def test_replica_given_twice():
    a = write(shifted(downstream(), "tracks", 0.0, 0.0002), "rep_a.parquet")
    b = path("rep_b.parquet")
    shutil.copy(a, b)
    for extra in ([], ["--test-produced-by", "job 123"]):
        rc, out = gate("--ref", REF, "--test", a, b, "--subset", SUB, "--average-test-replicas", *extra)
        assert rc == 3 and "given once" in out, out
    rc, out = gate("--ref", REF, "--test", a, a, "--subset", SUB, "--average-test-replicas")
    assert rc == 3, out


def test_copied_run_and_single_coincidence():
    g = generator(3, first_run=200)
    g2 = pd.concat([g[g.run != 203], g[g.run == 200].assign(run=203)], ignore_index=True)
    rc, out = gate("--ref", GREF, "--test", write(g2, "g_copyrun.parquet"), *GEN)
    assert rc == 3 and "same events and values" in out, out
    # one event that coincides across two runs is not a copied run
    g3 = g.copy()
    cols = [c for c in g3.columns if c != "run"]
    g3.loc[(g3.run == 201) & (g3.event == 5), cols] = g3.loc[(g3.run == 200) & (g3.event == 5), cols].to_numpy()
    rc, out = gate("--ref", GREF, "--test", write(g3, "g_coincidence.parquet"), *GEN)
    assert rc != 3, out


def test_subset_ranges():
    t = write(shifted(downstream(), "tracks", 0.0, 0.0002), "t_sub.parquet")
    assert gate("--ref", REF, "--test", t, "--subset", "1000:%d-0" % (N - 1))[0] == 3
    assert gate("--ref", REF, "--test", t, "--subset", "1000:0-%d" % (N - 2))[0] == 3
    assert gate("--ref", REF, "--test", t)[0] == 3


def test_threshold():
    t = write(shifted(downstream(), "tracks", 0.0, 0.0002), "t_thr.parquet")
    for bad in ("inf", "nan", "-0.001", "0"):
        rc, out = gate("--ref", REF, "--test", t, "--subset", SUB, "--threshold=" + bad)
        assert rc == 3 and "threshold" in out, (bad, out)


def test_other_generator_file_and_missing_stage():
    t = shifted(downstream(), "tracks", 0.0, 0.0002)
    assert gate("--ref", REF, "--test", write(t.assign(gen_file="b" * 16), "t_file.parquet"), "--subset", SUB)[0] == 3
    drop = [c for c in t.columns if c.startswith(("calo", "pfo"))]
    r2, t2 = write(downstream().drop(columns=drop), "r_nostage.parquet"), write(t.drop(columns=drop), "t_nostage.parquet")
    assert gate("--ref", r2, "--test", t2, "--subset", SUB)[0] == 3
    bad = t.copy()
    bad.loc[3, "tracks"] = np.nan
    assert gate("--ref", REF, "--test", write(bad, "t_nan.parquet"), "--subset", SUB)[0] == 3


def test_generation_mode():
    rc, out = gate("--ref", GREF, "--test", GTEST, *GEN, "--mode", "generation", *EXTRA, result=path("gen.json"))
    info = json.load(open(path("gen.json")))["info"]
    assert info["quantities"] == 17
    assert (rc, info["result"]) == ((0, "accepted") if info["beyond"] == 0 else (1, "not accepted")), out
    rc, out = gate("--ref", GREF, "--test", GTEST, *GEN, "--mode", "generation", result=path("gen2.json"))
    info = json.load(open(path("gen2.json")))["info"]
    assert (rc, info["result"]) == ((2, "incomplete") if info["beyond"] == 0 else (1, "not accepted")), out
    assert gate("--ref", GREF, "--test", GTEST, *GEN, "--mode", "generation", "--only", "stable")[0] == 3
    assert gate("--ref", GREF, "--test", GTEST, *GEN, "--mode", "generation", "--extra", "other:0:0.1")[0] == 3
    t = write(shifted(downstream(), "tracks", 0.0, 0.0002), "t_gen.parquet")
    assert gate("--ref", REF, "--test", t, "--subset", SUB, "--mode", "generation")[0] == 3


def test_divisor_near_zero():
    g = generator(1)
    g["w_pt_50_inf"] = np.abs(g.w) * np.random.default_rng(5).choice([-1.0, 1.0], len(g))
    rc, out = gate("--ref", write(g, "g_zero.parquet"), "--test", GTEST, *GEN, "--mode", "generation", *EXTRA)
    assert rc == 3 and "not clearly away from zero" in out, out


HEPMC = """HepMC::Version 3.02.05
HepMC::Asciiv3-START_EVENT_LISTING
W 0
E 0 1 4
U %s MM
W 2.0
P 1 0 2212 0 0 %s %s 0.938 4
P 2 0 2212 0 0 -%s %s 0.938 4
V -1 0 [1,2]
P 3 -1 211 %s 0 %s %s 0.139 1
P 4 -1 -211 0 %s %s %s 0.139 1
HepMC::Asciiv3-END_EVENT_LISTING
"""


def hepmc(name, unit, f):
    # two final-state pions: pT 0.5 GeV (below the 1 GeV cut) and pT 3 GeV
    v = [6500 * f, 6500 * f, 6500 * f, 6500 * f, 0.5 * f, 0.1 * f, 0.6 * f, 3.0 * f, 1.0 * f, 3.2 * f]
    with open(path(name), "w") as fh:
        fh.write(HEPMC % ((unit,) + tuple("%.6f" % x for x in v)))
    return path(name)


def test_hepmc_units():
    names = gen_event_summary.names()
    rows = {}
    for unit, f in (("GEV", 1.0), ("MEV", 1000.0)):
        (w, acc), = list(gen_event_summary.events(hepmc("u_%s.hepmc" % unit, unit, f)))
        rows[unit] = dict(zip(names, acc))
        assert w == 2.0
    g = rows["GEV"]
    assert g["stable"] == 2 and g["central"] == 1 and g["pt_2_5"] == 1 and g["pt_50_inf"] == 0
    assert abs(g["central_sumpt"] - 3.0) < 1e-9
    assert all(abs(rows["MEV"][k] - g[k]) < 1e-9 for k in names), rows
    # a second event without its own U record must not inherit the unit of the first
    one = open(path("u_MEV.hepmc")).read().split("\n")
    body = one[3:-2]
    second = [x for x in open(path("u_GEV.hepmc")).read().split("\n")[3:-2] if not x.startswith("U ")]
    open(path("u_two.hepmc"), "w").write("\n".join(one[:3] + body + second + one[-2:]))
    try:
        list(gen_event_summary.events(path("u_two.hepmc")))
        raise AssertionError("a second event without a U record was accepted")
    except SystemExit:
        pass
    text = open(path("u_GEV.hepmc")).read().replace("U GEV MM\n", "")
    open(path("u_none.hepmc"), "w").write(text)
    for bad in ("u_none.hepmc", hepmc("u_kev.hepmc", "KEV", 1.0)):
        try:
            list(gen_event_summary.events(path(bad) if not os.path.isabs(bad) else bad))
        except SystemExit:
            continue
        raise AssertionError("no error for " + bad)


def test_residual_nan():
    a, s = event_summary.clipped(np.array([0.2, -3.0]), 0.5, "x")
    assert list(a) == [0.2, 0.5] and list(s) == [0.2, -0.5]
    for bad in (np.nan, np.inf):
        try:
            event_summary.clipped(np.array([0.2, bad]), 0.5, "x")
        except SystemExit:
            continue
        raise AssertionError("a residual %r was accepted" % bad)


def test_power_zero_spread():
    reps = []
    for i in range(4):
        d = downstream(seed=10 + i).assign(event_id=np.arange(N))
        d["tracks"] = downstream(seed=10)["tracks"]   # no spread over the replicas
        reps.append(write(d, "pow_%d.parquet" % i))
    p = subprocess.run([sys.executable, os.path.join(HERE, "gate_power.py"), *reps, "--events", "1000",
                        "--result", path("pow.json")], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    q = {x["quantity"]: x for x in json.load(open(path("pow.json")))["quantities"]}
    assert q["tracks"]["within"] == 0 and q["tracks"]["pass_probability_at_zero_shift"] == 1.0


def main():
    failed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok    " + name)
            except AssertionError as e:
                failed += 1
                print("FAIL  " + name + ": " + str(e)[:600])
    shutil.rmtree(TMP, ignore_errors=True)
    print("%d failed" % failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
