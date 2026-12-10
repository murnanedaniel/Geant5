#!/usr/bin/env python3
"""Cost per chunk (channel job) and the slowest channel jobs, from packs with kept channel logs.

    gen_chunk_fit.py <out dir of the job> <label> [<label> ...] [--json out]

The packs must use the same seeds and differ in nevt_job only. For every run: channel jobs, CPU of the run
(/usr/bin/time), CPU of the channel jobs from their own timers, the wall time of the jobs ("Time in seconds"), and
which channels end last. The cost per chunk is fitted in two ways:
  between packs  difference of the CPU per run over the difference in the number of jobs, paired by seed
  within packs   least squares of job CPU against job events with one slope per channel and one common intercept
"""
import argparse, collections, glob, json, math, re, tarfile

ap = argparse.ArgumentParser()
ap.add_argument("out"); ap.add_argument("labels", nargs="+"); ap.add_argument("--json")
a = ap.parse_args()
res = {}
packs = {}
for lab in a.labels:
    runs = {}
    for f in glob.glob("%s/%s/run_*/run.json" % (a.out, lab)):
        r = json.load(open(f)); jobs = {}
        with tarfile.open(f.replace("run.json", "channel_logs.tgz")) as t:
            for m in t:
                p = m.name.split("/"); k = p[1] + "/" + p[2]; s = t.extractfile(m).read().decode(errors="replace") if m.isfile() else ""
                j = jobs.setdefault(k, {})
                if p[3] == "nevts":
                    j["n"] = int(s.split()[0])
                elif p[3] == "log_MINT2.txt":
                    c = re.findall(r"Time spent in Total\s*:\s*([-0-9.Ee+]+)", s); w = re.findall(r"Time in seconds:\s*(\d+)", s)
                    if c and w:
                        j.update(cpu=float(c[-1]), wall=int(w[-1]), end=m.mtime)
        jobs = {k: j for k, j in jobs.items() if j.get("n")}   # channels without events have no job
        if r["rc"] or r["seed"] in runs or any("cpu" not in j for j in jobs.values()) or sum(j["n"] for j in jobs.values()) != r["events_requested"]:
            raise SystemExit("%s: failed run, repeated seed, job without a timer or events missing" % f)
        runs[r["seed"]] = dict(jobs=jobs, cpu=r["time_v"]["user_s"] + r["time_v"]["sys_s"], out=r["events_out"],
                               end=r["marks"]["me_end"], start=r["marks"]["me_start"])
    packs[lab] = runs
    if set(runs) != set(packs[a.labels[0]]): raise SystemExit("%s: other seeds than %s" % (lab, a.labels[0]))
    n = len(runs); J = [x["jobs"] for x in runs.values()]
    last = collections.Counter(max(j, key=lambda k: j[k]["end"]).rsplit("_", 1)[0] if 0 else max(j, key=lambda k: j[k]["end"]) for j in J)
    # within-pack fit: cpu = a + b_channel * n
    g = collections.defaultdict(list)
    for j in J:
        for k, x in j.items():
            p, c = k.split("/"); g[p + "/" + c.split("_")[0]].append((x["n"], x["cpu"]))
    # eliminate the slopes: for each channel project out n
    saa = say = 0.0
    for v in g.values():
        if len({x for x, _ in v}) < 2: continue
        sxx = sum(x * x for x, _ in v); sx = sum(x for x, _ in v); sxy = sum(x * y for x, y in v)
        saa += len(v) - sx * sx / sxx; say += sum(y for _, y in v) - sx * sxy / sxx
    res[lab] = dict(runs=n, jobs_per_run=sum(map(len, J)) / n, events_per_run=sum(x["n"] for j in J for x in j.values()) / n,
                    run_cpu_s=sum(x["cpu"] for x in runs.values()) / n, job_cpu_s=sum(x["cpu"] for j in J for x in j.values()) / n,
                    longest_job_wall_s_mean=sum(max(x["wall"] for x in j.values()) for j in J) / n,
                    longest_job_wall_s_max=max(max(x["wall"] for x in j.values()) for j in J),
                    me_wall_s_mean=sum(x["end"] - x["start"] for x in runs.values()) / n,
                    within_pack_intercept_s=say / saa if saa else None, last_job=last.most_common(5),
                    slowest=sorted(((x["wall"], x["n"], k) for j in J for k, x in j.items()), reverse=True)[:5])
labs = a.labels; pairs = {}
for i in range(len(labs)):
    for k in range(i + 1, len(labs)):
        A, B = packs[labs[i]], packs[labs[k]]; s = sorted(set(A) & set(B))
        for what in ("run", "job"):
            d = []
            for x in s:
                dj = len(A[x]["jobs"]) - len(B[x]["jobs"])
                if dj:
                    ca, cb = [(q["cpu"] if what == "run" else sum(y["cpu"] for y in q["jobs"].values())) for q in (A[x], B[x])]
                    d.append((ca - cb) / dj)
            if len(d) > 1:
                m = sum(d) / len(d); pairs["%s - %s, %s CPU" % (labs[i], labs[k], what)] = dict(
                    s_per_extra_job=round(m, 3), se=round(math.sqrt(sum((y - m) ** 2 for y in d) / (len(d) - 1) / len(d)), 3), seeds=len(d))
# CPU per run by channel (jobs of one channel added), and the channels that change most from the first to the last pack.
by = {l: collections.Counter() for l in labs}
for l in labs:
    for x in packs[l].values():
        for k, y in x["jobs"].items(): by[l][re.sub(r"_\d+$", "", k)] += y["cpu"] / len(packs[l])
chan = {k: {l: round(by[l][k], 1) for l in labs} for k in sorted(set().union(*by.values()), key=lambda k: -abs(by[labs[0]][k] - by[labs[-1]][k]))[:12]}
out = dict(packs=res, between_packs=pairs, cpu_per_run_by_channel=chan)
if a.json: json.dump(out, open(a.json, "w"), indent=1)
for l, d in res.items(): print(l, {k: round(v, 3) if isinstance(v, float) else v for k, v in d.items()})
for l, d in pairs.items(): print(l, d)
