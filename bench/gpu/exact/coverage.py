"""Check output sizes against the independent action and walk counts before GPU replay."""
import json
import re
import sys

expected = int(sys.argv[2]) if len(sys.argv) > 2 else 16
from pathlib import Path

job = Path(sys.argv[1])
record = job / "record"
observed, pinned = [(job / tag / "w000/log.txt").read_text() for tag in ("observed", "pinned")]
identity = json.loads((job / "identity.json").read_text())
assert identity["identical"] and identity["events_compared"] == expected
for tag in ("observed", "pinned"):
    assert json.loads((job / f"{tag}.json").read_text())["pool"]["all_ok"]
for kind in ("ENGINE ", "SLAB_WALK gamma tracks=", "ELECTRON_MANAGER e- mode=", "ELECTRON_MANAGER e+ mode="):
    def extract(log):
        return sorted(line for line in log.splitlines() if line.startswith("G5_" + kind))
    assert extract(observed) and extract(observed) == extract(pinned), kind

def counts(prefix):
    line, = [s for s in observed.splitlines() if s.startswith("G5_" + prefix)]
    return {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)", line)}

def entries(pattern, size):
    files = sorted(record.glob(pattern))
    total = 0
    for path in files:
        n, remainder = divmod(path.stat().st_size, size)
        assert remainder == 0, path
        total += n
    print(pattern, len(files), total)
    return total

all_steps = counts("STEP_RECORD")
assert all_steps["counter"] and all_steps["draws"] > 0
assert entries("steps_*.bin", 200) == all_steps["steps"]
assert entries("secs_*.bin", 88) == all_steps["secondaries"]
assert entries("tracks_*.bin", 104) == sum(all_steps[k] for k in
    ("roots_entered", "roots_born", "born_from_calo_em", "reentered", "ends"))
walks = counts("SLAB_WALK gamma tracks=")
assert entries("*.walk", 128) == walks["walks"] + walks["planes_crossed"]
assert entries("*.input", 248) == entries("*.ref", 32) > 0
assert entries("*.places", 280) > 0
assert {f.stem for f in record.glob("*.input")} == set(map(str, range(16)))
regions = {line.split()[-1] for p in record.glob("names_*.txt") for line in p.read_text().splitlines()}
required = {"ECalBarrelRegion", "ECalEndcapRegion", "HCalBarrelRegion", "HCalEndcapRegion",
            "G5AbsorberECal", "G5AbsorberHCal"}
assert required <= regions, required - regions
print("all six regions, record lengths, pinned counts and event output checked")
