"""Seconds of event generation per channel, from the kept channel logs of a pack (channel_logs.tgz of every run).

    channel_times.py <pack dir> <out json>

The time of a channel job is its last "Time spent in Total" line, the virtual part its last "Time spent in Virtuals";
jobs of the same channel (GF<n>.0_<k>) are summed. Output: channel -> [seconds without the virtuals, seconds in virtuals].
"""
import glob, json, os, re, sys, tarfile
from collections import defaultdict

tot = defaultdict(lambda: [0.0, 0.0])
pat = re.compile(rb"Time spent in Total\s*:\s*([0-9.Ee+-]+)")
pv = re.compile(rb"Time spent in Virtuals\s*:\s*([0-9.Ee+-]+)")
for t in sorted(glob.glob(os.path.join(sys.argv[1], "run_*", "channel_logs.tgz"))):
    with tarfile.open(t) as tf:
        for m in tf.getmembers():
            if not m.name.endswith("log_MINT2.txt"):
                continue
            parts = os.path.normpath(m.name).split("/")
            chan = parts[-3] + "/" + parts[-2].split("_")[0]
            b = tf.extractfile(m).read()
            v, w = pat.findall(b), pv.findall(b)
            if v:
                virt = float(w[-1]) if w else 0.0
                tot[chan][0] += float(v[-1]) - virt
                tot[chan][1] += virt
json.dump(dict(tot), open(sys.argv[2], "w"), indent=0)
print(len(tot), "channels,", round(sum(a + b for a, b in tot.values())), "s, virtuals", round(sum(b for a, b in tot.values())), "s")
