#!/usr/bin/env python3
"""Physics gate, part 2: statistical equivalence of two sets of ddsim runs.

  python3 bench/gate/equivalence.py extract run1.root [run2.root ...] -o sample.json
  python3 bench/gate/equivalence.py report --reference ref.json --candidate cand.json \
      [--paired] [--margin 0.001] --json report.json --md report.md

Use it when bit identity is impossible by construction (another random stream, another
build). For each gate quantity it estimates the relative difference of the means,
candidate over reference minus one, and tests it against the margin (0.1% by default)
with two one-sided tests at 5%. A quantity is

  equivalent    if the 90% confidence interval lies inside +-margin,
  different     if the difference is beyond the margin at 5% after a Bonferroni correction
                for the number of quantities tested (with 35 quantities, stock against
                stock would otherwise show a "difference" by chance),
  inconclusive  otherwise: the sample cannot tell.

The overall verdict uses the primary quantities only: particles, tracker hits and
deposited energy, and cells and energy in the ECal and the HCal. The per-collection
quantities are listed as secondary, to show where a difference sits.

The report states the power for every quantity: the smallest margin this sample could
have confirmed with 80% probability if the true difference were zero ("resolvable
margin"), and the number of events needed to confirm the requested margin. The gate
passes only when every quantity is equivalent. An inconclusive result is not a pass.

--paired treats events with the same event number as the same generator event in both
samples and works on per-event differences. That removes the event-to-event spread of the
generator and is the right choice when both runs read the same input.
"""
import argparse
import json
import math
import sys

EVENT_NUMBER = "EventHeader/EventHeader.eventNumber"
PRIMARY = ("n_particles:MCParticles", "n_hits:tracker", "edep_gev:tracker", "n_cells:ECal", "energy_gev:ECal",
           "n_cells:HCal", "energy_gev:HCal")
Z90 = 1.6449  # one-sided 5%
Z_POWER = 1.2816  # 80% power for two one-sided tests at zero true difference: z(1 - 0.2/2)


def extract(paths):
    """Per-event gate quantities from EDM4hep files. Returns {event number: {quantity: value}}."""
    import awkward as ak
    import numpy as np
    import uproot
    events = {}
    for index, path in enumerate(paths):
        # Event numbers can repeat between the files of a sample, so with several files the
        # key is 'file index:event number'. Give the files in the same order on both sides.
        prefix = "%d:" % index if len(paths) > 1 else ""
        with uproot.open(path) as f:
            t = f["events"]
            evnum = np.array([int(x[0]) for x in t[EVENT_NUMBER].array(library="np")], dtype=np.int64)
            cols = {}
            tracker_n = np.zeros(len(evnum))
            tracker_e = np.zeros(len(evnum))
            for b in t.branches:
                tn = b.typename
                if "SimTrackerHitData" in tn:
                    e = t[b.name + "/" + b.name + ".eDep"].array()
                    n = ak.to_numpy(ak.num(e, axis=1)).astype(float)
                    s = ak.to_numpy(ak.sum(e, axis=1)).astype(float)
                    cols["n_hits:" + b.name] = n
                    cols["edep_gev:" + b.name] = s
                    if not b.name.startswith("Muon"):
                        tracker_n += n
                        tracker_e += s
                elif "SimCalorimeterHitData" in tn:
                    e = t[b.name + "/" + b.name + ".energy"].array()
                    cols["n_cells:" + b.name] = ak.to_numpy(ak.num(e, axis=1)).astype(float)
                    cols["energy_gev:" + b.name] = ak.to_numpy(ak.sum(e, axis=1)).astype(float)
                elif "CaloHitContributionData" in tn:
                    e = t[b.name + "/" + b.name + ".energy"].array()
                    cols["n_deposits:" + b.name] = ak.to_numpy(ak.num(e, axis=1)).astype(float)
                elif "MCParticleData" in tn:
                    p = t[b.name + "/" + b.name + ".PDG"].array()
                    cols["n_particles:" + b.name] = ak.to_numpy(ak.num(p, axis=1)).astype(float)
            cols["n_hits:tracker"] = tracker_n
            cols["edep_gev:tracker"] = tracker_e
            for group in ("ECal", "HCal"):
                for q in ("n_cells", "energy_gev"):
                    parts = [v for k, v in cols.items() if k.startswith(q + ":" + group)]
                    if parts:
                        cols["%s:%s" % (q, group)] = sum(parts)
            seen = set()
            for i, ev in enumerate(evnum):
                key = prefix + str(int(ev))
                if key in seen:
                    continue  # the serial run manager of the stock image stores every event twice
                seen.add(key)
                if key in events:
                    raise SystemExit("event %s appears in more than one file of the sample" % key)
                events[key] = {k: float(v[i]) for k, v in cols.items()}
    return {"schema": "geant5-gate-sample/1", "sources": [str(p) for p in paths], "events": events}


def _order(key):
    return tuple(int(x) for x in str(key).split(":"))


def _stats(ref, cand, paired):
    """Relative difference of means and its standard error."""
    n_r, n_c = len(ref), len(cand)
    m_r = sum(ref) / n_r
    m_c = sum(cand) / n_c
    if m_r == 0:
        return None
    ratio = m_c / m_r
    if paired:
        # Ratio estimator, delta method on per-event residuals c_i - R r_i.
        res = [c - ratio * r for r, c in zip(ref, cand)]
        var = sum(x * x for x in res) / (n_r - 1)
        se = math.sqrt(var / n_r) / abs(m_r)
    else:
        v_r = sum((x - m_r) ** 2 for x in ref) / (n_r - 1)
        v_c = sum((x - m_c) ** 2 for x in cand) / (n_c - 1)
        se = abs(ratio) * math.sqrt(v_r / (n_r * m_r * m_r) + (v_c / (n_c * m_c * m_c) if m_c else 0.0))
    return m_r, m_c, ratio - 1.0, se


def report(ref, cand, paired=False, margin=1e-3, quantities=None):
    er, ec = ref["events"], cand["events"]
    if paired:
        common = sorted(set(er) & set(ec), key=_order)
        if len(common) < 2:
            raise SystemExit("paired comparison needs events present in both samples")
        keys_r = keys_c = common
    else:
        keys_r, keys_c = sorted(er, key=_order), sorted(ec, key=_order)
    names = sorted(set(next(iter(er.values()))) & set(next(iter(ec.values()))))
    if quantities:
        names = [n for n in names if n in quantities]
    import statistics
    rows = []
    n_primary = max(1, len([q for q in names if q in PRIMARY]))
    n_secondary = max(1, len(names) - n_primary)
    for q in names:
        primary = q in PRIMARY
        z_diff = statistics.NormalDist().inv_cdf(1.0 - 0.05 / (n_primary if primary else n_secondary))
        r = [er[k][q] for k in keys_r]
        c = [ec[k][q] for k in keys_c]
        st = _stats(r, c, paired)
        if st is None:
            continue
        m_r, m_c, d, se = st
        lo, hi = d - Z90 * se, d + Z90 * se
        if -margin < lo and hi < margin:
            verdict = "equivalent"
        elif d - z_diff * se > margin or d + z_diff * se < -margin:
            verdict = "different"
        else:
            verdict = "inconclusive"
        resolvable = (Z90 + Z_POWER) * se
        n = len(r)
        rows.append({"quantity": q, "primary": primary, "mean_reference": m_r, "mean_candidate": m_c, "relative_difference": d,
                     "standard_error": se, "ci90": [lo, hi], "verdict": verdict,
                     "resolvable_margin_at_80pct_power": resolvable,
                     "events_needed_for_margin": int(math.ceil(n * (resolvable / margin) ** 2)) if se > 0 else n})
    rows.sort(key=lambda r: (not r["primary"], r["quantity"]))
    verdicts = [r["verdict"] for r in rows if r["primary"]]
    overall = "pass" if rows and all(v == "equivalent" for v in verdicts) else (
        "fail" if any(v == "different" for v in verdicts) else "inconclusive")
    return {"schema": "geant5-gate-equivalence/1", "paired": paired, "margin": margin, "primary_quantities": list(PRIMARY),
            "events_reference": len(keys_r), "events_candidate": len(keys_c),
            "test": "two one-sided tests at 5% on the relative difference of means; power quoted at 80%",
            "overall": overall, "quantities": rows}


def to_markdown(rep, title="Equivalence report"):
    out = ["# %s" % title, "",
           "Margin: %.3g%%. Events: %d reference, %d candidate, %s. Test: %s." % (
               100 * rep["margin"], rep["events_reference"], rep["events_candidate"],
               "paired by event number" if rep["paired"] else "unpaired", rep["test"]),
           "", "Verdict of the gate: %s." % rep["overall"], "",
           "| Quantity | Set | Reference mean | Relative difference | 90% interval | Verdict | Resolvable margin (80% power) | Events needed for the margin |",
           "|---|---|---|---|---|---|---|---|"]
    for r in rep["quantities"]:
        out.append("| %s | %s | %.6g | %+.3f%% | %+.3f%% to %+.3f%% | %s | %.3f%% | %d |" % (
            r["quantity"], "primary" if r["primary"] else "secondary", r["mean_reference"], 100 * r["relative_difference"], 100 * r["ci90"][0],
            100 * r["ci90"][1], r["verdict"], 100 * r["resolvable_margin_at_80pct_power"],
            r["events_needed_for_margin"]))
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("extract")
    p.add_argument("files", nargs="+")
    p.add_argument("-o", "--out", required=True)
    p = sub.add_parser("report")
    p.add_argument("--reference", required=True, help="sample JSON from `extract`")
    p.add_argument("--candidate", required=True)
    p.add_argument("--paired", action="store_true")
    p.add_argument("--margin", type=float, default=1e-3)
    p.add_argument("--json")
    p.add_argument("--md")
    p.add_argument("--title", default="Equivalence report")
    a = ap.parse_args(argv)
    if a.cmd == "extract":
        s = extract(a.files)
        with open(a.out, "w") as f:
            json.dump(s, f)
        print("%d events from %d files -> %s" % (len(s["events"]), len(a.files), a.out))
        return 0
    with open(a.reference) as f:
        ref = json.load(f)
    with open(a.candidate) as f:
        cand = json.load(f)
    rep = report(ref, cand, paired=a.paired, margin=a.margin)
    rep["reference"], rep["candidate"] = a.reference, a.candidate
    if a.json:
        with open(a.json, "w") as f:
            json.dump(rep, f, indent=1)
    md = to_markdown(rep, a.title)
    if a.md:
        with open(a.md, "w") as f:
            f.write(md)
    print(md)
    return {"pass": 0, "fail": 1, "inconclusive": 2}[rep["overall"]]


if __name__ == "__main__":
    sys.exit(main())
