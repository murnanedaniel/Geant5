"""Check the stock and shared simulation paths before localizing the first unequal primary step."""
from pathlib import Path
import json
from collections import Counter
import sys

from draws import fingerprint, vertices


def receipts(folder, e):
    tracks = {}
    for line in (folder / f'primary-{e}.txt').read_text().splitlines():
        values = line.split()
        track, index, pdg, actual, marked = map(int, values[:5])
        assert len(values) == (23 if index else 5) and min(index, actual, marked) >= 0
        steps = tracks.setdefault(track, {})
        assert index not in steps
        steps[index] = (pdg, actual, marked, values[5:])
    assert tracks and all(0 in steps for steps in tracks.values())
    return tracks


def inspect(root, prior):
    dirs = []
    for arm in ['record','parents']:
        path = Path(arm) / 'production/w000'
        assert vertices(root,arm) == vertices(prior,arm)
        now = fingerprint(root / path / 'edm4hep.root')
        old = fingerprint(prior / path / 'edm4hep.root')
        assert now['duplicate_entries'] == old['duplicate_entries'] == 0
        assert len(now['collections']) == 37 and len(now['events']) == 32 and now['events'] == old['events']
        dirs.append(root / path)
    counts = Counter()
    species = {}
    for e in range(32):
        ref, test = (receipts(d, e) for d in dirs)
        assert set(ref) == set(test)
        for key, a in ref.items():
            b = test[key]
            assert a[0][0] == b[0][0]
            c = Counter(tracks=1)
            for label, data in zip(('record','parents'),(a,b)):
                _, actual, marked, _ = data[0]
                c[label+'_engine'] += actual
                c[label+'_proxy'] += marked
                c[label+'_count_difference'] += int(actual != marked)
            for i in sorted(set(a).union(b)-{0}):
                if i not in a or i not in b:
                    c['first_missing'] += 1
                    break
                if a[i][3] != b[i][3]:
                    c['first_change_step_'+str(i)] += 1
                    c['first_change_after_prefix'] += int(max(a[i][2],b[i][2])>16384)
                    c['first_change_missed_draws'] += int(a[i][1]!=a[i][2] or b[i][1]!=b[i][2])
                    c['first_change_draw_counts_differ'] += int(a[i][2]!=b[i][2])
                    c['first_change_prepoint'] += int(a[i][3][2:10]!=b[i][3][2:10])
                    break
            else:
                c['unchanged_sample'] += 1
            counts.update(c)
            species.setdefault(str(abs(a[0][0])),Counter()).update(c)
    assert counts['tracks'] == 5093 and min(counts['record_engine'], counts['parents_engine']) > 0
    (root/'report.json').write_text(json.dumps(dict(totals=counts,species=species),indent=1)+'\n')
    print(counts)


if __name__ == '__main__':
    inspect(*map(Path,sys.argv[1:]))
