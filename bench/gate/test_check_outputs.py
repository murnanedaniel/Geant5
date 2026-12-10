#!/usr/bin/env python3
"""Tests of check_outputs.py on small made-up runs: each kind of damage by a failed write has to be found."""
import contextlib, io, json, os, shutil, sys, tempfile
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_outputs as co

N, RUNS = 40, [1000, 1002, 1004, 1006, 1008]
TABLES = ["tracker_simhits", "tracker_hits", "tracks", "truth_tracks", "particles", "calo_cells", "calo_clusters", "pfos", "particles_full", "generator_particles"]


def save(df, summary, run_dir):
    x = pa.table({k: np.asarray(v) for k, v in df.items()})
    pq.write_table(x.replace_schema_metadata({b"g5_inputs": json.dumps(co.event_summary.table_hashes(run_dir)).encode()}), summary)


def make(t):
    rng = np.random.default_rng(1)
    for r in RUNS:
        base = {c: rng.poisson(1000, N) for c in co.WATCH}
        for arm in ("ref", "cand"):
            g, d, s = "%s/%s_g4/run_%d" % (t, arm, r), "%s/%s/%d" % (t, arm, r - 1000), "%s/%s_sum" % (t, arm)
            for x in (g, d, s):
                os.makedirs(x, exist_ok=True)
            open(g + "/ddsim.log", "w").write("G5_DDSIM_DONE rc=0\n")
            open(g + "/edm4hep.root", "w").write("x")
            json.dump({"events": N}, open(d + "/window.json", "w"))
            json.dump({"n_input_entries": N, "n_events": N}, open(d + "/pandora_slices.json", "w"))
            for c in TABLES:
                os.makedirs(d + "/" + c)
                pq.write_table(pa.table({"event_id": np.arange(N), "x": rng.random(N)}), "%s/%s/%s.parquet" % (d, c, c))
            save({"gen_event": np.arange(N), **{c: v + rng.integers(-9, 10, N) for c, v in base.items()}}, "%s/run_%d.parquet" % (s, r), d)


def run(damage=None):
    with tempfile.TemporaryDirectory() as t, contextlib.redirect_stdout(io.StringIO()) as out:
        make(t)
        if damage:
            damage(t)
        rc = co.main(["--events", str(N), "--runs", *map(str, RUNS), "--arm", "ref:%s/ref_g4:%s/ref:%s/ref_sum" % (t, t, t),
                      "--arm", "cand:%s/cand_g4:%s/cand:%s/cand_sum" % (t, t, t)])
    return rc, out.getvalue()


def cut(t):
    f = t + "/cand/4/calo_cells/calo_cells.parquet"
    b = open(f, "rb").read()
    open(f, "wb").write(b[: len(b) // 2])


def zeros(t):  # right length, but a block inside the file never reached the disk
    f = t + "/cand/4/calo_cells/calo_cells.parquet"
    b = bytearray(open(f, "rb").read())
    b[4:200] = bytes(196)
    open(f, "wb").write(b)


def short(t):
    pq.write_table(pa.table({"event_id": np.arange(N - 1)}), t + "/cand/4/tracks/tracks.parquet")


def low(t):  # complete file, half of the hits missing in one run
    f = t + "/cand_sum/run_1004.parquet"
    x = pq.read_table(f).to_pandas()
    x["tracker_simhits"] //= 2
    save(x, f, t + "/cand/4")


def empties(t):
    f = t + "/cand_sum/run_1004.parquet"
    x = pq.read_table(f).to_pandas()
    x.loc[0, "calo_cells"] = 0
    save(x, f, t + "/cand/4")


def other_production(t):  # the same generator events, the summary of another production of them
    f = t + "/cand/4/tracks/tracks.parquet"
    pq.write_table(pa.table({"event_id": np.arange(N), "x": np.zeros(N)}), f)


def other_directory(t):  # nine directories are there, but not the one that is needed
    shutil.move(t + "/cand/4/pfos", t + "/cand/4/something")


def no_record(t):
    f = t + "/cand_sum/run_1004.parquet"
    pq.write_table(pq.read_table(f).replace_schema_metadata(None), f)


TESTS = {"other production": other_production, "other directory": other_directory, "no record": no_record,
         "cut": cut, "zeros": zeros, "short": short, "low": low, "empties": empties,
         "log": lambda t: open(t + "/cand_g4/run_1004/ddsim.log", "a").write("SysError in <TFile::WriteBuffer>: No space left on device\n"),
         "window": lambda t: json.dump({"events": N - 1}, open(t + "/cand/4/window.json", "w")),
         "missing": lambda t: shutil.rmtree(t + "/cand/4/pfos")}
rc, out = run()
assert rc == 0, out
for name, damage in TESTS.items():
    rc, out = run(damage)
    assert rc == 1 and "1004" in out, (name, out)
    print("ok  ", name, "|", [l for l in out.splitlines() if l.startswith("BAD")][0][:150])
