"""Apply the predeclared paired event interval and power rules to the step summaries."""
import csv
import math
from collections import Counter, defaultdict

import numpy as np

N = 112
B = 2000
rng = np.random.default_rng(63085429)
weights = rng.multinomial(N, np.full(N, 1 / N), size=B).astype(float)
variables = ["true_mm", "geometric_mm", "loss_MeV", "deflection_rad", "lateral_mm"]
metrics = variables + [f"{q}_cdf{k}" for q in variables for k in range(1, 10)]
metrics += ["transport", "msc", "ionisation", "brems", "annihilation", "coulomb", "other", "stop"]
energies = ["rest", "0_to_0.1", "0.1_to_1", "1_to_10", "10_to_100", "100_to_1000", "1000_plus"]
safeties = ["boundary", "0_to_0.001", "0.001_to_0.1", "0.1_to_1", "1_plus"]
for species in ["electron", "positron", "photon", "other"]:
    metrics += ["child_" + species] + [f"child_{species}_{e}" for e in energies]
assert len(metrics) == 90
results = []
fields = ["pdg", "material", "energy_MeV", "safety_mm", "quantity", "events", "observations",
          "cpu", "gpu", "shift_pct", "se_pct", "power_at_zero", "decision", "reason"]


def measure(label, quantity, events, n, cpu, gpu, se, reason=""):
    shift = (gpu / cpu - 1) if cpu > 0 else math.nan
    power = math.nan
    if se > 0 and math.isfinite(se):
        power = max(0.0, math.erf((0.001 / se - 2) / math.sqrt(2)))
    if events < 100:
        reason = "events"
    elif n < 10000:
        reason = "observations"
    elif cpu <= 0:
        reason = "zero reference"
    elif not (math.isfinite(se) and se > 0):
        reason = "indeterminate error"
    decision = "unresolved"
    if not reason:
        if abs(shift) + 2 * se < 0.001:
            decision = "pass"
        elif abs(shift) - 2 * se > 0.001:
            decision = "fail"
        else:
            reason = "overlap"
    results.append([*label, quantity, events, n, cpu, gpu, shift * 100, se * 100, power, decision, reason])


def compare(label, counts, data, calibrated):
    n = int(counts.sum())
    events = int((counts > 0).sum())
    totals = data.sum(axis=0)
    central = totals / n
    # For each paired bootstrap draw the denominators (number of steps)
    # of the CPU and GPU means are identical and cancel in their ratio.
    nums = weights @ data[:, 1]
    dens = weights @ data[:, 0]
    with np.errstate(divide="ignore", invalid="ignore"):
        err = np.std(nums / dens, axis=0, ddof=1)
    for k, name in enumerate(metrics):
        reason = ""
        if 5 <= k < 50:
            if not calibrated:
                reason = "no calibration"
            elif np.min(np.minimum(totals[:, k], n - totals[:, k])) < 100:
                reason = "tail"
        if k >= 50 and np.min(totals[:, k]) < 100:
            reason = "tail"
        if k >= 50 and np.max(totals[:, k]) == 0:
            reason = "empty category"
        if reason == "no calibration":
            measure(label, name, events, n, math.nan, math.nan, math.nan, reason)
        else:
            measure(label, name, events, n, *central[:, k], err[k], reason)


def rows(name):
    with open(name) as src:
        for line in src:
            yield line.split()


edges = {tuple(line[:4]) for line in rows("deciles.txt")}
grouped = defaultdict(dict)
for line in rows("sums.txt"):
    key = tuple(line[:4])
    event = int(line[4])
    assert 0 <= event < N and event not in grouped[key]
    grouped[key][event] = (int(line[5]), np.array(line[6:], dtype=float).reshape(2, 90))
by_charge = {pdg: np.zeros(N) for pdg in (11, -11)}
for key, group in sorted(grouped.items()):
    pdg, mat, energy, safety = key
    counts = np.zeros(N)
    data = np.zeros((N, 2, 90))
    for i, (count, pair) in group.items():
        counts[i], data[i] = count, pair
    assert np.isfinite(data).all()
    assert np.all(data[:, :, 50:57].sum(axis=2) == counts[:, None])
    by_charge[int(pdg)] += counts
    compare((pdg, mat, energies[int(energy)], safeties[int(safety)]), counts, data, key in edges)

# Use the empirical inverse CDF. Compress the support before combining the
# per-event histograms so a single very long draw sequence cannot exhaust RAM.
draws = np.loadtxt("draws.txt", dtype=np.int64)
for charge, totals in by_charge.items():
    records = draws[draws[:, 0] == charge]
    support, inverse = np.unique(records[:, 3], return_inverse=True)
    hist = np.zeros((2, N, len(support)))
    np.add.at(hist, (records[:, 2], records[:, 1], inverse), records[:, 4])
    assert np.all(hist.sum(axis=2) == totals)
    values = []
    for side in hist:
        combined = np.vstack((side.sum(axis=0), weights @ side))
        count = combined.sum(axis=1)
        cdf = combined.cumsum(axis=1)
        values.append([combined @ support / count] +
                      [support[(cdf >= q * count[:, None]).argmax(axis=1)] for q in (0.99, 0.999)])
    for name, a, b in zip(["draw_mean", "draw_p99", "draw_p999"], *values):
        se = np.std(b[1:] / a[1:], ddof=1)
        measure((charge, "all", "all", "all"), name, int((totals > 0).sum()), int(totals.sum()),
                a[0], b[0], se, "tail" if totals.sum() < 100000 and name != "draw_mean" else "")

with open("gate.csv", "w", newline="") as out:
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(fields)
    writer.writerows(results)
print("events", N, "strata", len(grouped), "paired steps", int(sum(x.sum() for x in by_charge.values())))
print("all", dict(Counter(r[-2] for r in results)))
print("unresolved", dict(Counter(r[-1] for r in results if r[-2] == "unresolved")))
for name in variables + metrics[50:58] + ["child_electron", "child_photon"]:
    print(name, dict(Counter(r[-2] for r in results if r[4] == name)))
print("draw comparisons and largest failing strata, one per quantity")
print(*fields)
for row in results[-6:]:
    print(*row)
for name in variables + metrics[50:58] + ["child_electron", "child_photon"]:
    fails = [r for r in results if r[4] == name and r[-2] == "fail"]
    if fails:
        print(*max(fails, key=lambda r: r[6]))
