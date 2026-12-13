"""Compare each device event key to the actual process launch record."""
import json
from pathlib import Path
import sys

pool=Path(sys.argv[1])
run=json.loads(pool.with_suffix(".json").read_text())
seen=set()
for worker in run["workers"]:
    file=pool/worker["tag"]/"log.txt"
    events=0
    for line in file.open():
        if line.startswith("G5_LIVE "):
            fields=dict(pair.split("=",1) for pair in line.split()[1:])
            key=int(fields["key"])
            assert key not in seen and key>>16==worker["seed"]
            assert key%65536==int(fields["event"])==events
            seen.add(key)
            events+=1
    assert events==run["layout"]["events_per_proc"]
print("checked distinct Philox event keys",len(seen))
