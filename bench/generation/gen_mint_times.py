#!/usr/bin/env python3
"""Time per task of a MadGraph5_aMC@NLO process, summed over its channel logs.

    gen_mint_times.py <label>=<dir or .tgz> [<label>=<dir or .tgz> ...] [--json out.json] [--require log_MINT2.txt]

Every channel job of an NLO run ends its log with a table "Time spent in <task> : <seconds>"
and with the MadLoop statistics (loop points tried, reduction tool per point, points redone in
quadruple precision). This script sums both over all logs of one process, per log file name
(log_MINT0.txt and log_MINT1.txt are the two grid steps, log_MINT2.txt is event generation; log.txt is a copy
of the last step of each channel and is skipped), and
prints the labels side by side. Reduction tool codes ("Unit return code"): 1 CutTools, 6 Ninja,
7 COLLIER, 9 CutTools in quadruple precision.
"""
import collections
import io
import json
import os
import re
import sys
import tarfile


def logs(src):
    if os.path.isdir(src):
        for root, _, files in os.walk(src):
            for f in files:
                if f.startswith("log_MINT") and f.endswith(".txt") and "/G" in root:
                    yield f, open(os.path.join(root, f), errors="replace").read()
    else:
        with tarfile.open(src) as t:
            for m in t:
                if (m.isfile() and os.path.basename(m.name).startswith("log_MINT") and m.name.endswith(".txt")
                        and "/G" in os.path.dirname("/" + m.name)):
                    yield os.path.basename(m.name), io.TextIOWrapper(t.extractfile(m), errors="replace").read()


def collect(src):
    out = {}
    for name, text in logs(src):
        d = out.setdefault(name, {"files": 0, "time_s": collections.Counter(), "unit": collections.Counter(),
                                  "loop_points": 0, "quadruple": 0, "incomplete": 0})
        if "Time spent in Total" not in text:
            d["incomplete"] += 1  # a job that did not reach its summary: counted, not summed
            continue
        d["files"] += 1
        for m in re.finditer(r"Time spent in (\w+)\s*:\s*([-0-9.Ee+]+)", text):
            d["time_s"][m.group(1)] += float(m.group(2))
        for m in re.finditer(r"#Unit\s+(\d+)\s+=\s+(\d+)", text):
            d["unit"][m.group(1)] += int(m.group(2))
        d["loop_points"] += sum(int(x) for x in re.findall(r"Total points tried:\s+(\d+)", text))
        d["quadruple"] += sum(int(x) for x in re.findall(r"Quadruple precision used:\s+(\d+)", text))
    return out


def main():
    args = [a for a in sys.argv[1:] if "=" in a and not a.startswith("--")]
    res = {}
    for a in args:
        label, src = a.split("=", 1)
        res[label] = collect(src)
    labels = list(res)
    names = sorted({n for r in res.values() for n in r})
    for n in names:
        print(f"== {n}")
        for lab in labels:
            d = res[lab].get(n)
            if d:
                print(f"  {lab}: {d['files']} logs, {d['incomplete']} without a summary, {d['loop_points']} loop points, "
                      f"{d['quadruple']} in quadruple precision, reduction codes {dict(d['unit'])}")
        tasks = sorted({k for lab in labels for k in res[lab].get(n, {}).get("time_s", {})},
                       key=lambda k: -max(res[lab].get(n, {}).get("time_s", {}).get(k, 0) for lab in labels))
        print("  " + "task".ljust(22) + "".join(lab.rjust(14) for lab in labels) + ("   ratio" if len(labels) == 2 else ""))
        for k in tasks:
            v = [res[lab].get(n, {}).get("time_s", {}).get(k, 0.0) for lab in labels]
            if max(v) == 0:
                continue
            line = "  " + k.ljust(22) + "".join(f"{x:14.0f}" for x in v)
            if len(labels) == 2 and v[0] > 0:
                line += f"   {v[1] / v[0]:5.2f}"
            print(line)
    if "--require" in sys.argv:
        need = sys.argv[sys.argv.index("--require") + 1]
        missing = [lab for lab in labels if not res[lab].get(need, {}).get("files")]
        if missing:
            sys.exit(f"no complete {need} in: {', '.join(missing)}")
    if "--json" in sys.argv:
        with open(sys.argv[sys.argv.index("--json") + 1], "w") as f:
            json.dump(res, f, indent=1)


if __name__ == "__main__":
    main()
