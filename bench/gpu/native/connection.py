"""A regression bridge to the last independent sample. Preserve any differences."""
import json
from pathlib import Path
import sys

base = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(base/'gate'), str(base/'gpu/shower')]
from bitwise import compare, fingerprint
from readback import read
from primary_receipts import digest

root, folder, rank = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3])
astra = root.parent
run = 1040+2*rank
reference = astra/'p3-gate-63112424'
hashes = reference/'production.sha256'
assert digest(hashes) == '4b4ed15fd16bc02cf0d1a5f474d4544fc8938693d46aeb2c41656b1de15fbd6a'
expected = {astra / name: key for key, name in (line.split(None, 1) for line in hashes.read_text().splitlines())}
origin = astra / 'pool-63112417' / f'run_{run}'
source = json.loads((origin/'production.json').read_text())
assert (root/'common.sha256').read_text().splitlines()[rank].split()[0] == source['input']['sha256']
assert source['layout']['seed'] == run and source['layout']['events_per_proc'] == 128
stock = reference / 'g4' / f'run_{run}' / 'edm4hep.root'
assert digest(stock) == expected[stock]
worker = root/'native'/f'w00{rank}'
result = compare(fingerprint(stock), fingerprint(worker/'edm4hep.root'))
assert result['events_compared'] == 128 and result['collections_compared'] == 37
assert result['duplicate_entries'] == [0, 0]
result['run'] = run
failures = []
for i in range(128):
    name = f'contributions-{i}.bin'
    prior = origin / 'production/w000' / name
    if digest(worker / name) != expected[prior]:
        failures.append(i)
result['raw_different'] = failures
hits = read(worker, bank=dict(seed=run, events=128, log=folder/'log.txt'))
assert all(not n for k, n in hits.items() if k not in ('events', 'contributions'))
result['matched'] = hits['contributions']
result['equivalent_files'] = bool(result['identical'] and not failures)
(folder / 'report.json').write_text(json.dumps(result, indent=1)+'\n')
