"""Acceptance counters of the event generation per channel, summed over the runs of a pattern: one JSON with events, trials and points above the bound.
    collect_logs.py <out json> <channel_logs.tgz pattern> ...
"""
import collections, glob, json, multiprocessing, re, sys, tarfile
PAT = {"novi": r"events generated, novi:\s+(\d+)", "virt": r"events generated, virt:\s+(\d+)", "over_novi": r"upper bound failure, novi:\s+(\d+)",
       "over_virt": r"upper bound failure, virt:\s+(\d+)", "cpu": r"Time spent in Total\s*:\s*([\d.E+-]+)", "calls": r"another call to the function:\s+(\d+)"}


def one(f):
    C = collections.defaultdict(collections.Counter)
    with tarfile.open(f) as T:
        for m in T:
            if not m.name.endswith("log_MINT2.txt"):
                continue
            t = T.extractfile(m).read().decode(errors="replace")
            p = m.name.split("/")
            c = C[p[1] + "/" + p[2].split("_")[0]]
            v = {k: float(q.group(1)) if (q := re.search(r, t)) else 0.0 for k, r in PAT.items()}
            for k, x in v.items():
                c[k] += x
            q = re.search(r"Generation efficiencies:\s+(\S+)\s+(\S+)", t)
            if q:
                for k, e in zip(("novi", "virt"), map(float, q.groups())):
                    if e > 0:
                        c["trials_" + k] += v[k] / e
    return C


if __name__ == "__main__":
    files = sorted(f for p in sys.argv[2:] for f in glob.glob(p))
    S = collections.defaultdict(collections.Counter)
    with multiprocessing.Pool(8) as pool:
        for C in pool.imap_unordered(one, files):
            for k, c in C.items():
                S[k].update(c)
    json.dump({"runs": len(files), "channels": S}, open(sys.argv[1], "w"))
    print(sys.argv[1], len(files), "files", len(S), "channels")
