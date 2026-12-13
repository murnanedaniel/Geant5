"""Keep the graph occupancy search tied to each measured and verified bank."""
from itertools import permutations
from pathlib import Path
import csv
import hashlib
import json
import re
import statistics
import sys

from fresh_report import report

WIDTHS = [128, 96, 64, 32, 224, 256, 160, 192]
CONTROL = 512


def choices(n):
    assert 0 < n < 1024
    return dict(charged=WIDTHS[n & 7], photon=WIDTHS[(n >> 3) & 7],
                collisions=WIDTHS[(n >> 6) & 7], single_wave=bool(n & 512))


def hashfile(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def score(root, job, requested):
    folder = root / ('p3-scale-' + job)
    report(folder)
    programs = list(map(int, (folder / 'programs').read_text().strip().split(',')))
    assert [p['variant'] for p in requested] == programs
    log = (folder / 'log').read_text()
    done = re.findall(r'compact_verified rank=(\d+) group=(\d+) schedule=(\d+) waves=(\d+)', log)
    checked = [(int(i), int(j), int(p)) for i, j, p, w in done if int(w)>0]
    assert sorted(checked) == sorted((i,j,p) for i in range(4) for j in range(5) for p in programs)
    assert not re.search(r'differences [1-9]', log)
    with (folder / 'rates.csv').open() as f:
        data = list(csv.DictReader(f))
    timed = {p: [float(r['ms_per_event']) for r in data if int(r['schedule']) == p
                 and int(r['rep']) >= 0] for p in programs}
    assert all(len(trials) == 5 and min(trials)>0 for trials in timed.values())
    baseline = statistics.median(timed[CONTROL])
    for row in requested:
        p = row['variant']
        trials = timed[p]
        median = statistics.median(trials)
        yield dict(row, job=job, median=median, low=min(trials), high=max(trials),
                   fitness=baseline/median, rate_sha256=hashfile(folder/'rates.csv'),
                   verification_sha256=hashfile(folder/'log'), physics_pass=False)


def propose(previous):
    children = []
    seen = {r['variant'] for r in previous}

    def add(code, parents):
        if code > 0 and (code not in seen or code == CONTROL and not children) and len(children) < 8:
            children.append(dict(variant=code, parents=parents, **choices(code)))
            seen.add(code)
    add(CONTROL, [])
    if not previous:
        for code in (1, 2, 3, 8, 64, 73, 585):
            add(code, [CONTROL])
    else:
        ranked = sorted(previous, key=lambda r: (-r['fitness'], r['variant']))
        parents = list(dict.fromkeys(r['variant'] for r in ranked))[:4]
        for a, b in permutations(parents, 2):
            add((a & 7) | (b & ~7), [a,b])
            add((a & 63) | (b & ~63), [a,b])
        for bit in [512, 2, 8, 64, 1, 4, 16, 32, 128, 256]:
            for p in parents:
                add(p ^ bit, [p])
    assert len(children) == 8
    return children


if __name__ == '__main__':
    base, build, dest = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
    archive = []
    children = propose(archive)
    for job in sys.argv[4:]:
        archive.extend(score(base, job, children))
        children = propose(archive)
    with dest.open('x') as out:
        json.dump(dict(build=build, archive=archive, children=children), out, indent=2)
        out.write('\n')
    print('delivery512.sbatch', build, 'evolve', *(c['variant'] for c in children))
