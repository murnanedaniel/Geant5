"""Recompute the decision from four device logs and the CPU identity check."""
import argparse
import json
import re
import statistics
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("cpu", type=Path)
parser.add_argument("gpu", type=Path)
args = parser.parse_args()
identity = json.loads((args.cpu / "identity.json").read_text())
assert identity["identical"] and identity["events_compared"] == 16
log = (args.cpu / "observed/w000/log.txt").read_text()
recorded = int(re.search(r"G5_STEP_RECORD steps=(\d+)", log)[1])
names = "total invalid stopped rest high hard sb rb moller bhabha flight boundary dropped children late nuclear checksum".split()
totals = dict.fromkeys(names, 0)
events = set()
elapsed = control = 0
for device in range(4):
    lines = (args.gpu / f"device-{device}.log").read_text().splitlines()

    def row(start):
        matches = [line.split() for line in lines if line.startswith(start + " ")]
        assert len(matches) == 1, start
        return matches[0]

    info = row("device")
    assert "A100" in " ".join(info)
    assert int(info[info.index("partition")+1]) == device
    ids = set(map(int, info[info.index("events")+1:]))
    assert ids.isdisjoint(events)
    events.update(ids)
    counts = list(map(int, row("counts")[1:]))
    assert len(names) == len(counts)
    n = counts[0]
    assert n == int(row("valid")[1]) == int(info[info.index("inputs")+1])
    assert counts[1] == 0
    for key, value in zip(names, counts):
        totals[key] += value
    ms = statistics.median(map(float, row("charged")[2:7]))
    old = statistics.median(map(float, row("control")[2:7]))
    elapsed += ms
    control += old
    print(f"GPU {device}  {n:,} steps  {ms:.6f} ms  {ms*1e6/n:.5f} ns  {n*1e3/ms:.6g}/s")
assert len(events) == 16
n = totals["total"]
assert 0 < n < recorded
assert all(totals[key] for key in "rest high hard sb rb moller bhabha flight boundary children".split())
print({k: v for k, v in totals.items() if k != "checksum"})
ns = elapsed*1e6/n
rate = 1e9/ns
print(f"partial control {control*1e6/n:.5f} ns per input, ratio {elapsed/control:.4f}")
print(f"charged {ns:.5f} ns, {rate:.6g}/s, {rate/8.8e7:.5f} and {rate/1.44e8:.5f} of shower requirements")
print("STOP" if ns > 14.3 else "TEST EQUALITY")
