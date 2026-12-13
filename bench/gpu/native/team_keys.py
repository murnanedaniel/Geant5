"""Compare each device event key to the actual process launch record."""
import json
from pathlib import Path
import sys

pool=Path(sys.argv[1])
run=json.loads(pool.with_suffix(".json").read_text())
seen=set()
for worker in run["workers"]:
    file=pool/worker["tag"]/"log.txt"
    events=set()
    for line in file.open():
        # An unrelated thread can still be printing a multi-call
        # occupancy line when the complete summary is appended.
        if "G5_LIVE " in line:
            assert line.count("G5_LIVE ")==1
            record=line.split("G5_LIVE ",1)[1].split()
            assert record[-1].startswith("protected_late=")
            fields=dict(pair.split("=",1) for pair in record)
            assert len(fields)==len(record)
            key=int(fields["key"])
            assert key not in seen and key>>16==worker["seed"]
            assert key%65536==int(fields["event"])
            seen.add(key)
            events.add(int(fields["event"]))
    assert events==set(range(run["layout"]["events_per_proc"])) and run["layout"]["threads"]==4
print("checked distinct Philox event keys",len(seen))
