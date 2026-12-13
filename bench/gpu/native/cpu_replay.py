"""Audit a fresh stock transport, plan the two file orders, and compare summary values by their stored bits."""
import csv
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "gate"))
from check_outputs import from_tables
from options_active import drop_per_calorimeter, official_options
from physics_gate import BIASES, DOWNSTREAM, RATIOS
from same_options import options

RUNS = (1032, 1034, 1036, 1038)
N = 256
FULL = 1280
ARMS = ("generator", "aligned")
KEYS = ["run", "gen_file", "gen_event"]
ID = KEYS + ["event_id"]
DROP = "deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3"
MANIFEST = Path("results/em-tuning-2026-12-11/gate_final/drop_alone.json")
REQUIRED = set(DOWNSTREAM) | {q[1] for q in RATIOS + BIASES}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_text())


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for data in iter(lambda: stream.read(1 << 22), b""):
            h.update(data)
    return h.hexdigest()


def archive(run, root):
    info = read(MANIFEST)["info"]
    files = info["test_files_sha256"]
    require(info["test_events"] == 102400 and len(files) == 80, "wrong reference manifest")
    name, = [p for p in files if "/official-drop/" in p and p.endswith(f"/summaries_cand/run_{run}.parquet")]
    path = root / name
    require(digest(path) == files[name], f"{path} reference digest")
    return path, path.parents[1] / "runs" / str(run)


def transport(run, out, source, old):
    prior = read(old / "run.json")
    require(prior["seed"] == prior["run"] == run and prior["rc"] == 0 and
            prior["events"] == int(prior["events_in_file"]) == FULL and prior["threads"] == 42,
            f"run {run} archived production")
    window = read(old / "window.json")
    require(window["window_ns"] == 25 and window["keep_rule"] and window["events"] == FULL and
            not window["event_order"] and not window["events_repeated"] and not window["events_moved"],
            f"run {run} historical window")
    meta = read(out / "production.json")
    worker, = meta["workers"]
    layout = meta["layout"]
    require(meta["pool"]["all_ok"] and layout["procs"] == 1 and worker["tag"] == "w000" and
            worker["events_done"] == layout["events_per_proc"] == N and
            worker["first_event"] == layout["first_event"] == 0 and
            worker["threads"] == layout["threads"] == prior["threads"] and
            worker["seed"] == layout["seed"] == run, f"run {run} replay layout")
    require(meta["input"]["sha256"] == digest(source) == prior["input_sha256"] and
            Path(meta["input"]["path"]) == source, f"run {run} full source")
    require(meta["steering_extra"] == [
        "--late-limit", "25.5", "--readout-window", "25.0", "--slab-walk", "both",
        "--electron-manager", "lean", "--zero-field", "on", "--late-finish", "hit",
        "--constant-field", "on", "--ui", "/run/eventModulo~1", "--em-settings", DROP],
        f"run {run} steering")
    raw = out / "production/w000"
    path = raw / "log.txt"
    log = path.read_text(errors="replace")
    marker = "G5_LIBS geant4=/tmp/g5install/bo-pgo3-g4/lib dd4hep=/tmp/g5install/bo-pgo3-dd4hepmt/lib"
    require(marker in log.splitlines() and "G5_LIVE " not in log, f"run {run} CPU backend")
    active = options(path)
    require(active["slab_walk gamma"] and active["slab_walk neutron"] and
            active["constant_field"] == "on" and float(active["time_limit"]) == 25.5 and
            float(active["readout_window"]) == 25 and official_options(log, 42) and
            drop_per_calorimeter(log, DROP, 42) > 0, f"run {run} inactive CPU option")
    events = read(raw / "bench.json")["events"]
    require(sorted(e["event"] for e in events) == list(range(N)), f"run {run} local event IDs")
    return dict(input_sha256=prior["input_sha256"], seed=run, threads=42, archive_dd4hep=prior["dd4hep"],
                replay_backend=marker, raw_sha256=digest(raw / "edm4hep.root"))


def permutation(run, path, sha):
    # No physics columns enter this function. event_id orders entries within a run.
    keys = pq.read_table(path, columns=ID).to_pandas()
    require(len(keys) == FULL and keys.run.eq(run).all() and keys.gen_file.eq(sha[:16]).all() and
            sorted(keys.gen_event) == list(range(FULL)) and keys.event_id.is_unique and
            keys.event_id.is_monotonic_increasing, f"run {run} archived keys")
    positions = np.argsort(keys.gen_event.to_numpy())[:N].tolist()
    aligned = [None] * N
    overflow = []
    for gen, slot in enumerate(positions):
        if slot < N:
            aligned[slot] = gen
        else:
            overflow.append(gen)
    holes = [slot for slot, gen in enumerate(aligned) if gen is None]
    for slot, gen in zip(holes, overflow):
        aligned[slot] = gen
    require(sorted(aligned) == list(range(N)), f"run {run} alignment")
    return dict(archive_position=positions, generator=list(range(N)), aligned=aligned,
                overflow=overflow, holes=holes)


def plan(out, source, root):
    for run in RUNS:
        d = out / f"run_{run}"
        inp = source / f"{run}.hepmc"
        path, old = archive(run, root)
        record = transport(run, d, inp, old)
        record.update(permutation(run, path, record["input_sha256"]))
        record["archive_sha256"] = digest(path)
        with inp.open() as stream:
            headers = []
            for line in stream:
                if line.startswith("E "):
                    headers.append(int(line.split()[1]))
                    if len(headers) == N:
                        break
        require(len(set(headers)) == N, f"run {run} HepMC headers")
        record["headers"] = headers
        # This list is read only by shower/serial.py to permute existing ROOT entries.
        (d / "headers.txt").write_text("".join(f"E {headers[g]}\n" for g in record["aligned"]))
        (d / "order.json").write_text(json.dumps(record, indent=1))
        print(run, "events outside original slots", len(record["overflow"]), flush=True)


def provenance(run, old, reco):
    prior, now = [read(d / "digi_provenance.json") for d in (old, reco)]
    unit = run - 1000
    require(prior["events"] == FULL and now["events"] == N and prior["threads"] == now["threads"] == 12 and
            prior["seed_string"] == now["seed_string"] == f"ttbar_v20_run{unit}" and
            prior["seed_source"] == now["seed_source"] == "config digitization_seed_replay" and
            prior["seed"] == now["seed"] and Path(now["input_file"]).samefile(reco / "edm4hep.root"),
            f"run {run} digitization seed")
    a, b = [read(d / "pandora_slices.json") for d in (old, reco)]
    require(a["reset_randgauss_per_event"] and b["reset_randgauss_per_event"] and
            a["n_slices"] == b["n_slices"] == 8 and b["n_events"] == b["n_input_entries"] == N and
            b["status"] == "ok" and a["resources"] == b["resources"], f"run {run} Pandora")
    return now["seed"]


def summary(path, run, record, order=None):
    filters = [("gen_event", "<", N)] if order is None else None
    df = pq.read_table(path, filters=filters).to_pandas()
    require(df.columns.is_unique and REQUIRED.issubset(df) and not df.isna().any().any() and
            df.run.eq(run).all() and df.gen_file.eq(record["input_sha256"][:16]).all() and
            sorted(df.gen_event) == list(range(N)) and df.event_id.is_unique and
            df.event_id.is_monotonic_increasing, f"{path} invalid summary")
    if order is not None:
        require(df.gen_event.tolist() == order, f"{path} wrong digitization order")
    return df.set_index(KEYS).sort_index()


def difference(a, b, column):
    x, y = a[column].to_numpy(), b[column].to_numpy()
    require(x.dtype == y.dtype and x.dtype.kind in "iuf" and
            np.isfinite(x).all() and np.isfinite(y).all(), f"{column} incompatible or nonfinite")
    return x.view(f"u{x.itemsize}") != y.view(f"u{y.itemsize}")


def counts(diff, same):
    changed = np.logical_or.reduce(list(diff.values()))
    groups = {"simhits_and_particles": ("tracker_simhit", "particles"),
              "tracker_digitization": ("tracker_hit",),
              "tracks": ("tracks", "truth_tracks", "res_"),
              "calorimeter": ("calo_",), "pfo": ("pfo",)}
    by_group = {}
    for group, prefixes in groups.items():
        mask = np.logical_or.reduce([v for k, v in diff.items() if k.startswith(prefixes)])
        by_group[group] = dict(same=int((mask & same).sum()), shifted=int((mask & ~same).sum()))
    return dict(events=len(same), shifted=int((~same).sum()), different=int(changed.sum()),
                changed_events_by_group=by_group,
                different_at_same_position=int((changed & same).sum()),
                different_at_shifted_position=int((changed & ~same).sum()),
                by_column={c: int(mask.sum()) for c, mask in diff.items()})


def compare(out, root):
    report = []
    for run in RUNS:
        events = []
        path, old = archive(run, root)
        record = read(out / f"run_{run}/order.json")
        require(record["archive_sha256"] == digest(path) and
                all(record[k] == v for k, v in permutation(run, path, record["input_sha256"]).items()),
                f"run {run} changed manifest")
        ref = summary(path, run, record)
        audit = read(out / f"window-{run}.json")
        require(not audit["failures"] and audit["totals"]["events"] == N and
                audit["totals"]["parents"] == audit["totals"]["daughters"], f"run {run} readout")
        fingerprints = None
        for arm in ARMS:
            d = out / arm
            edm = d / "g4" / f"run_{run}"
            reco = d / "reco/runs" / str(run - 1000)
            require((reco / "edm4hep.root").samefile(edm / "edm4hep.root") and
                    digest(edm / "edm4hep.root") == (edm / ".done").read_text().split()[0],
                    f"{arm} run {run} changed reconstruction input")
            fp = read(edm / "edm4hep.json")
            require(fp["identical"] and fp["collections"] == 37 and fp["entries"] == N and
                    sorted(fp["indices"]) == list(range(N)) and
                    set(fp["events"]) == set(map(str, record["headers"])) and
                    (fingerprints is None or fingerprints == fp["events"]), f"{arm} run {run} fingerprints")
            fingerprints = fp["events"]
            seed = provenance(run, old, reco)
            replay = d / "summaries" / f"run_{run}.parquet"
            require(from_tables(str(replay), str(reco), False) is None, f"{replay} table hashes")
            test = summary(replay, run, record, record[arm])
            require(test.index.equals(ref.index) and set(test) == set(ref), f"{replay} wrong rows or columns")
            slots = np.argsort(record[arm])
            same = slots == record["archive_position"]
            ids = difference(ref, test, "event_id")
            diff = {c: difference(ref, test, c) for c in ref if c != "event_id"}
            detail = counts(diff, same)
            row = dict(run=run, arm=arm, digi_seed=seed, archive_sha256=record["archive_sha256"],
                       summary_sha256=digest(replay), event_id_differences=int(ids.sum()), **detail)
            row["ordered_identity"] = not (row["different"] or row["shifted"] or row["event_id_differences"])
            report.append(row)
            print(run, arm, "displaced", row["shifted"], "events with changed values", row["different"],
                  "changed at same position", row["different_at_same_position"], flush=True)
            for gen, slot in enumerate(slots):
                events.append(dict(run=run, arm=arm, gen_file=record["input_sha256"][:16], gen_event=gen,
                                   header=record["headers"][gen], raw_entry=fp["indices"][slot],
                                   archive_position=record["archive_position"][gen], position=slot,
                                   archive_event_id=ref.event_id.iloc[gen], event_id=test.event_id.iloc[gen],
                                   different=" ".join(c for c, mask in diff.items() if mask[gen])))
        with (out / f"events-{run}.csv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(events[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(events)
    (out / "identity.json").write_text(json.dumps(report, indent=1) + "\n")
    print("Ordered identity by arm", {a: all(r["ordered_identity"] for r in report if r["arm"] == a)
                                      for a in ARMS})


if __name__ == "__main__":
    mode, output, inputs, reference = sys.argv[1:]
    if mode == "plan":
        plan(Path(output), Path(inputs), Path(reference))
    elif mode == "compare":
        compare(Path(output), Path(reference))
    else:
        raise SystemExit("expected plan or compare")
