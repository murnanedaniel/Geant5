"""Audit the published interval decisions and coverage using the gate CSV alone."""
import csv
import math
import sys
from collections import Counter, defaultdict

counts = {}
comparisons = defaultdict(set)
outcomes = Counter()
classes = defaultdict(Counter)
draws = {}
decisive = []
with open(sys.argv[1], newline="") as stream:
    for row in csv.DictReader(stream):
        key = tuple(row[k] for k in ("pdg", "material", "energy_MeV", "safety_mm"))
        pdg, material, _, _ = key
        q = row["quantity"]
        n = int(row["observations"])
        events = int(row["events"])
        assert q not in comparisons[key]
        comparisons[key].add(q)
        if material == "all":
            assert draws.setdefault(pdg, n) == n and q.startswith("draw_")
            family = "draws"
        else:
            assert counts.setdefault(key, n) == n
            if "_cdf" in q:
                family = "decile fractions"
            elif q.startswith("child_"):
                family = "secondary counts" if q.count("_") == 1 else "secondary spectra"
            elif q == "stop":
                family = "stopping"
            elif q in {"true_mm", "geometric_mm", "deflection_rad", "loss_MeV", "lateral_mm"}:
                family = "continuous means"
            else:
                family = "limiting process"
        cpu, gpu, shift, se, power = (float(row[k]) for k in
            ("cpu", "gpu", "shift_pct", "se_pct", "power_at_zero"))
        decision = row["decision"]
        outcomes[decision] += 1
        classes[family][decision] += 1
        if cpu > 0:
            assert math.isclose(shift, 100 * (gpu - cpu) / cpu, abs_tol=1e-10, rel_tol=1e-10)
        if se > 0 and math.isfinite(se):
            expected = max(0, math.erf((0.1 / se - 2) / math.sqrt(2)))
            assert math.isclose(power, expected, abs_tol=1e-10)
        if decision != "unresolved":
            assert n >= 10000 and events >= 100 and cpu > 0 and se > 0
            low, high = shift - 2*se, shift + 2*se
            if decision == "pass":
                assert -0.1 < low <= high < 0.1
            else:
                assert decision == "fail" and (high < -0.1 or low > 0.1)
                if family == "continuous means":
                    decisive.append(((abs(shift) - 0.1) / se, key, q, n, shift, se, power))
        else:
            assert row["reason"]

assert set(draws) == {"-11", "11"}
for pdg, n in draws.items():
    assert sum(num for key, num in counts.items() if key[0] == pdg) == n
    assert comparisons[pdg, "all", "all", "all"] == {"draw_mean", "draw_p99", "draw_p999"}
assert all(len(comparisons[key]) == 90 for key in counts)
print("paired inputs", sum(counts.values()), "strata", len(counts), "outcomes", dict(outcomes))
for name, group in sorted(classes.items()):
    print(name, group["pass"], group["fail"], group["unresolved"])
if decisive:
    print("largest standardized departure in continuous means", max(decisive))
