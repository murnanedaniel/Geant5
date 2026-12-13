"""Read-only development audit on completed CPU and native outputs. Run in the production image."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

import numpy as np
import uproot

N = 256
RUNS = (1032, 1034, 1036, 1038)
CPU = "p3-cpureplay-63112873"
NATIVE = "p3-gate-63109500"
MANIFESTS = (
    ("p3-window-63114333/large.sha256", "0a6259c2bc8694fb00f719622caba1bfde5383d69fb3d3c456d9dd0369011e68"),
    (NATIVE + "/production.sha256", "f0efa4b6d79b72a8669fb7e41bbae227b35108bd53ea5847854f024a85df2f26"),
)
XYZ = ("x", "y", "z")
MOM = ["momentum." + c for c in XYZ]
BIRTH = ["PDG", "generatorStatus", "charge", "mass", "time"] + MOM + ["vertex." + c for c in XYZ]
HIT = ["cellID", "eDep", "time", "pathLength", "quality"] + MOM + ["position." + c for c in XYZ]
SPECIES = {11: "electron", 13: "muon", 22: "photon", 211: "pion", 321: "kaon", 2212: "proton",
           2112: "neutron", 130: "kaon_long", 12: "neutrino", 14: "neutrino", 16: "neutrino"}


def require(condition, description):
    if not condition:
        raise ValueError(description)


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 22), b""):
            sha.update(chunk)
    return sha.hexdigest()


def verify(base, source, run):
    gen_digest = digest(source)
    result = dict(run=run, gen_sha256=gen_digest)
    paths = [base / CPU / "generator", base / NATIVE]
    files = [p / "g4" / f"run_{run}" / "edm4hep.root" for p in paths]
    for label, pool, file, (name, expected) in zip(("cpu", "native"), (CPU, "pool-63109497"), files, MANIFESTS):
        meta = json.loads((base / pool / f"run_{run}/production.json").read_text())
        layout = meta["layout"]
        require(meta["pool"]["all_ok"] and layout["seed"] == run and layout["procs"] == 1 and
                layout["first_event"] == 0 and layout["events_per_proc"] == N and
                meta["input"]["sha256"] == gen_digest, f"{label} run {run} production")
        manifest = base / name
        require(digest(manifest) == expected, name)
        names = {str(file), str(file.relative_to(base)), str(file.relative_to(base / (CPU if label == "cpu" else NATIVE)))}
        checks = [h for h, p in (line.split(None, 1) for line in manifest.read_text().splitlines())
                  if str(Path(p)) in names]
        require(len(checks) == 1 and digest(file) == checks[0], f"{file} digest or manifest membership")
        result[label + "_sha256"] = checks[0]
    return files, result


def signature(pdg, x, y, z):
    pt = math.hypot(x, y)
    zone = "central" if pt and abs(math.asinh(z / pt)) < 2.5 else "forward"
    band = "below0.1" if pt < .1 else "0.1to1" if pt < 1 else "1to5" if pt < 5 else "from5"
    return SPECIES.get(abs(pdg), "other"), band, zone


def key(pdg, x, y, z):
    # Equality at the EDM momentum precision. Collapse either sign of zero.
    return struct.pack("<ifff", pdg, x or 0., y or 0., z or 0.)


def generator(source):
    """Use the original particle ordinal across all P records. Never resolve collisions by order."""
    events = []
    offset = 4
    with source.open() as stream:
        for line in stream:
            if "IO_GenEvent" in line and line.startswith("H"):
                offset = 3
            elif line.startswith("E "):
                if len(events) == N:
                    break
                ordinal, unit = 0, None
                particles = {}
                events.append((int(line.split()[1]), particles))
            elif line.startswith("U "):
                unit = {"GEV": 1., "MEV": .001}[line.split()[1].upper()]
            elif line.startswith("P "):
                p = line.split()
                if int(p[offset + 5]) == 1:
                    pdg = int(p[offset - 1])
                    xyz = [unit * float(v) for v in p[offset:offset + 3]]
                    require(all(map(math.isfinite, xyz)), "nonfinite source momentum")
                    particles[ordinal] = key(pdg, *xyz), signature(pdg, *xyz)
                ordinal += 1
    require(len(events) == len({e for e, _ in events}) == N and all(p for _, p in events), "generator prefix")
    return events


def fields(tree, collection, names):
    return {name: tree[f"{collection}/{collection}.{name}"].array(library="np") for name in names}


def packed(columns, i, names):
    arrays = [columns[n][i] for n in names]
    require(all(x.ndim == 1 and len(x) == len(arrays[0]) and x.dtype.kind in "iuf" and
                np.isfinite(x).all() for x in arrays), "invalid EDM fields")
    data = np.empty(len(arrays[0]), dtype=[(n, x.dtype) for n, x in zip(names, arrays)])
    for n, x in zip(names, arrays):
        data[n] = x
    return data


def inputs(file, events):
    with uproot.open(file) as f:
        tree = f["events"]
        ids = tree["EventHeader/EventHeader.eventNumber"].array(library="np")
        require(len(ids) == N and all(len(v) == 1 and int(v[0]) == e for v, (e, _) in zip(ids, events)),
                f"{file} header order")
        info = "events___CollectionTypeInfo/events___CollectionTypeInfo."
        cids = dict(zip(*[f["podio_metadata"][info + x].array()[0].tolist() for x in ("name", "collectionID")]))
        require(len(cids) == len(set(cids.values())), "collection IDs")
        mc = fields(tree, "MCParticles", BIRTH + ["parents_begin", "parents_end"])
        parents = fields(tree, "_MCParticles_parents", ["index", "collectionID"])
        hits = {}
        for name in sorted(tree.keys(recursive=False)):
            if tree[name].typename != "vector<edm4hep::SimTrackerHitData>" or name.lower().startswith("muon"):
                continue
            actual = {k.split("/", 1)[1][len(name) + 1:] for k in tree.keys() if k.startswith(name + "/")}
            require(actual == set(HIT), f"{name} hit fields {actual}")
            hits[name] = fields(tree, name, HIT), fields(tree, f"_{name}_particle", ["index", "collectionID"])
        require(hits, "no tracker hits")
        for i, (_, particles) in enumerate(events):
            yield receipt(particles, i, mc, parents, hits, cids["MCParticles"])


def receipt(particles, i, mc, parents, hits, mc_id):
    """Resolve one file independently using only HepMC identities and its own truth links."""
    birth = packed(mc, i, BIRTH)
    n = len(birth)
    stable = np.flatnonzero(birth["generatorStatus"] == 1)
    by_key = defaultdict(list)
    for j in stable:
        by_key[key(int(birth["PDG"][j]), *(birth[k][j] for k in MOM))].append(j)
    multiplicity = Counter(k for k, group in particles.values())
    status, resolved = {}, {}
    for ordinal, (k, group) in particles.items():
        candidates = by_key.get(k, ())
        if multiplicity[k] != 1 or len(candidates) > 1:
            status[ordinal] = "ambiguous"
        elif not candidates:
            status[ordinal] = "missing"
        else:
            j, = candidates
            status[ordinal] = "unique"
            resolved[j] = ordinal

    def indices(links):
        idx = links["index"][i]
        cid = links["collectionID"][i]
        require(len(cid) == len(idx) and (cid == mc_id).all() and ((idx >= 0) & (idx < n)).all(), "MC links")
        return idx

    parent = indices(parents)
    lo, hi = mc["parents_begin"][i], mc["parents_end"][i]
    require(len(lo) == len(hi) == n and ((lo >= 0) & (lo <= hi) & (hi <= len(parent))).all(), "parent spans")

    def ancestor(j):
        seen = set()
        while j not in resolved:
            require(j not in seen, "cycle in ancestry")
            seen.add(j)
            if birth["generatorStatus"][j] != 0:
                return None, "other_generator"
            if hi[j] != lo[j] + 1:
                return None, "missing_or_multiple_parents"
            j = parent[lo[j]]
        return resolved[j], "descendant" if seen else "linked"

    counts, linked, schema = Counter(), defaultdict(list), []
    total = 0
    for name, (data, links) in hits.items():
        rows = packed(data, i, HIT)
        schema.append((name, rows.dtype.descr))
        owner = indices(links)
        require(len(owner) == len(rows), "tracker ownership")
        total += len(owner)
        if not len(owner):
            continue
        order = np.argsort(owner, kind="stable")
        stops = np.r_[0, np.flatnonzero(np.diff(owner[order])) + 1, len(order)]
        for start, stop in zip(stops[:-1], stops[1:]):
            ordinal, origin = ancestor(owner[order[start]])
            group = ("unresolved", "all", "all") if ordinal is None else particles[ordinal][1]
            counts[(origin,) + group] += int(stop - start)
            if origin == "linked":
                # Preserve within-collection order. Omit only the raw link, already resolved above.
                for h in rows[order[start:stop]]:
                    linked[ordinal].append((name, int(h["cellID"]), h.tobytes()))
    require(sum(counts.values()) == total, "tracker count partition")
    tracks = {o: (birth[j].tobytes(), linked[o]) for j, o in resolved.items()}
    return (birth.dtype.descr, schema), status, tracks, counts, int(len(stable) - len(resolved))


def compare(base, source, run):
    source = source / f"{run}.hepmc"
    files, identity = verify(base, source, run)
    events = generator(source)
    totals = defaultdict(Counter)
    rows, variations = [], []
    for i, (a, b) in enumerate(zip(*(inputs(file, events) for file in files))):
        require(a[0] == b[0], f"run {run} EDM schema mismatch")
        header, particles = events[i]
        c = Counter()
        for ordinal, (_, group) in particles.items():
            entry = Counter(stable=1)
            for label, side in zip(("cpu", "native"), (a, b)):
                entry[label + "_" + side[1][ordinal]] += 1
            if ordinal in a[2] and ordinal in b[2]:
                x, hx = a[2][ordinal]
                y, hy = b[2][ordinal]
                entry["unique_pair"] += 1
                entry["same_birth"] += int(x == y)
                if hx or hy:
                    entry["with_hits"] += 1
                    entry["cpu_linked_hits"] += len(hx)
                    entry["native_linked_hits"] += len(hy)
                    if not (hx and hy):
                        category = "cpu_only" if hx else "native_only"
                    elif hx == hy:
                        category = "ordered_equal"
                    elif sorted(hx) == sorted(hy):
                        category = "order_only"
                    elif [h[:2] for h in hx] == [h[:2] for h in hy]:
                        category = "same_cells_changed_values"
                    else:
                        category = "different_cells_or_count"
                    entry[category] += 1
                    entry["birth_and_hits_equal"] += int(x == y and hx == hy)
                    entry["cpu_hits_on_changed_records"] += len(hx) if hx != hy else 0
            c.update(entry)
            totals[group].update(entry)
        require(c["unique_pair"] > 0, f"run {run} event {i} no matches")
        require(c["with_hits"] == sum(c[k] for k in HIT_OUTCOMES), "track partition")
        rows.append(dict(run=run, gen_event=i, header=header, cpu_unassigned_status1=a[4],
                         native_unassigned_status1=b[4], cpu_total_hits=sum(a[3].values()),
                         native_total_hits=sum(b[3].values()), **c))
        variations.append((a[3], b[3]))
    require(len(rows) == N, "short input")
    identity["collections"] = [k for k, _ in a[0][1]]
    return identity, rows, totals, variations


HIT_OUTCOMES = ("cpu_only", "native_only", "ordered_equal", "order_only",
                "same_cells_changed_values", "different_cells_or_count")
COUNTS = ["stable", "cpu_unique", "native_unique", "cpu_missing", "native_missing", "cpu_ambiguous",
          "native_ambiguous", "unique_pair", "same_birth", "with_hits", *HIT_OUTCOMES,
          "birth_and_hits_equal", "cpu_linked_hits", "native_linked_hits", "cpu_hits_on_changed_records"]
GROUP = ["species", "pt_GeV", "eta_region"]


def save(path, columns, rows):
    with path.open("x", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=columns, restval=0, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def partition(variations):
    groups = sorted(set().union(*(counts.keys() for pair in variations for counts in pair)))
    x, y = [np.array([[pair[j][g] for g in groups] for pair in variations], dtype=float) for j in range(2)]
    diff = y - x
    delta = diff.sum(axis=1)
    require(np.array_equal(delta, [sum(b.values()) - sum(a.values()) for a, b in variations]), "event closure")
    centered = delta - delta.mean()
    ss = centered @ centered
    require(ss > 0, "no count variance")
    fraction = centered @ (diff - diff.mean(axis=0)) / ss
    require(abs(fraction.sum() - 1) < 1.e-10, "variance closure")
    omitted = []
    for i in range(len(RUNS)):
        subset = diff[np.arange(len(delta)) // N != i]
        v = subset.sum(axis=1)
        v -= v.mean()
        require(v @ v > 0, "no leave-one-run-out variance")
        omitted.append(v @ (subset - subset.mean(axis=0)) / (v @ v))
    for j, g in enumerate(groups):
        yield dict(zip(["link", *GROUP], g), cpu_hits=int(x[:, j].sum()), native_hits=int(y[:, j].sum()),
                   affected_events=int((diff[:, j] != 0).sum()), delta_sd=diff[:, j].std(ddof=1),
                   signed_variance_share=fraction[j], max_abs_delta=int(abs(diff[:, j]).max()),
                   omit_one_min=min(f[j] for f in omitted), omit_one_max=max(f[j] for f in omitted))


def main(base, source, out):
    identities, events, variations = [], [], []
    totals = defaultdict(Counter)
    with ProcessPoolExecutor(max_workers=len(RUNS)) as executor:
        futures = [executor.submit(compare, base, source, run) for run in RUNS]
        for job in futures:
            identity, rows, groups, counts = job.result()
            identities.append(identity)
            events.extend(rows)
            variations.extend(counts)
            for group, values in groups.items():
                totals[group].update(values)
    require(len({r["gen_sha256"] for r in identities}) == len(RUNS), "reused source")
    require(all(r["collections"] == identities[0]["collections"] for r in identities), "collection changes")
    groups = [dict(zip(GROUP, group), **values) for group, values in sorted(totals.items())]
    require(all(sum(e.get(k, 0) for e in events) == sum(g.get(k, 0) for g in groups) for k in COUNTS),
            "group closure")
    breakdown = sorted(partition(variations), key=lambda r: -r["signed_variance_share"])
    save(out / "events.csv", ["run", "gen_event", "header", "cpu_unassigned_status1",
                              "native_unassigned_status1", "cpu_total_hits", "native_total_hits", *COUNTS], events)
    save(out / "signatures.csv", GROUP + COUNTS, groups)
    save(out / "variation.csv", list(breakdown[0]), breakdown)
    delta = np.array([r["native_total_hits"] - r["cpu_total_hits"] for r in events])
    report = dict(inputs=identities, events=len(events), tracker_delta_sd=float(delta.std(ddof=1)),
                  **{k: sum(e.get(k, 0) for e in events) for k in COUNTS})
    with (out / "primary.json").open("x") as stream:
        json.dump(report, stream, indent=2)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
