"""Signs per Born multiplicity and run of all productions that kept their parton events; one row per run."""
import collections, glob, gzip, json, multiprocessing, os, re, sys
def one(f):
    C = collections.Counter(); tot = None
    try:
        with gzip.open(f, "rt") as it:
            for l in it:
                if l.lstrip().startswith("<event") and "eventgroup" not in l:
                    k = int(re.search(r"npNLO='\s*(-?\d+)", l).group(1)); C["%d%s" % (k, "-" if float(next(it).split()[2]) < 0 else "+")] += 1
    except Exception as e:
        return {"file": f, "error": str(e)}
    r = json.load(open(os.path.join(os.path.dirname(f), "run.json")))
    p = f.split(os.sep)
    return {"job": p[-4], "pack": p[-3], "run": p[-2], "seed": r["seed"], "rc": r["rc"], "requested": r["events_requested"], "n": C}
if __name__ == "__main__":
    fs = sorted(glob.glob(sys.argv[1])); print(len(fs), "files", flush=True)
    with multiprocessing.Pool(8) as p, open(sys.argv[2], "w") as o:
        for r in p.imap_unordered(one, fs): o.write(json.dumps(r) + "\n"); o.flush()
