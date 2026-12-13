"""Capacity, source and receipt checks for four complete golden files."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import json
import multiprocessing as mp
import os
from pathlib import Path
import shutil
import subprocess
import sys

SIZE = 1280
RANKS = 4


def require(condition, item):
    if not condition:
        raise ValueError(item)


def load(filename):
    return json.loads(filename.read_text())


def capacity(base, source):
    # Plan against the actual full output of the same two deployed engines.
    prior = base/'p3-whole-63121722-feedback'
    estimate = Counter()
    for rank in range(RANKS):
        run = 1032 + 2*rank
        with (source/f'{run}.hepmc').open('rb') as f:
            events = [int(b.split()[1]) for b in f if b.startswith(b'E ')]
        require(events == list(range(SIZE)), 'unexpected generator sequence')
        require(0 < run < 65536 and SIZE <= 65536, 'event-key capacity')
        for engine in ('native', 'external'):
            worker = prior/engine/f'w00{rank}'
            estimate[engine] += (worker/'edm4hep.root').stat().st_size
            estimate['logs'] += (worker.parent/f'w{rank}.log').stat().st_size
            if engine == 'native':
                for e in range(128):
                    estimate['raw'] += (worker/f'contributions-{e}.bin').stat().st_size
    disk = shutil.disk_usage(base)
    fs = os.statvfs(base)
    expected = sum(estimate.values())*SIZE//128
    needed = max(400_000_000_000, 2*expected)
    # Global statvfs values do not reflect project quotas. Check both.
    report = subprocess.check_output(['showquota','-N','-B','-C','m4958'],universal_newlines=True)
    row, = [line.split() for line in report.splitlines() if line.split()[:1]==['m4958']]
    gib = int(row[2])-int(row[1])-1
    inodes = int(row[5])-int(row[4])
    require(gib*(1<<30)>=needed and inodes>=30000,'project output quota headroom')
    print(json.dumps(dict(baseline=63121722, project_free_gib=gib, project_free_inodes=inodes, events=RANKS*SIZE, sizes_512=estimate,
                          expected=expected, required_free=needed, free=disk.free,
                          free_inodes=fs.f_favail)), flush=True)
    require(disk.free >= needed and fs.f_favail >= 4*RANKS*SIZE, 'insufficient output headroom')


def read_part(folder, bank, number):
    module = Path(__file__).resolve().parents[1]/'shower'
    sys.path.insert(0, str(module))
    from readback import read
    first = number*160
    result = read(folder, bank=bank, entry_range=(first,first+160))
    require(result['events']==160 and result['contributions']>0, 'empty readback slice')
    return result


def read_all(folder, bank):
    require(bank['events']==SIZE, 'wrong full input size')
    with ProcessPoolExecutor(max_workers=8, mp_context=mp.get_context('spawn')) as pool:
        parts = list(pool.map(partial(read_part, folder, bank), range(8)))
    result = {field:sum(item[field] for item in parts) for field in parts[0]}
    require(result['events']==SIZE, 'readback coverage')
    return result


def identity(root, prior, rank, engine, fingerprint):
    from stageout_check import read as work
    per = 256 if engine=='native' else 128
    original = root.parent/'p3-whole-63118673' if engine=='native' else prior
    require(prior.name=='p3-whole-63119977', 'wrong region control')
    require((root/'scope').read_text().strip()=='early', 'wrong scope')
    same = root.parent/'p3-whole-63121722-feedback'
    for name in ('device.sha256', 'early.sha256', 'common.sha256', 'policy', 'scope', 'startup','target'):
        require((root/name).read_bytes()==(same/name).read_bytes(), 'changed timing control '+name)
    for name in ('common.sha256','early.sha256'):
        require((root/name).read_bytes()==(prior/name).read_bytes(), 'changed prefix '+name)
    require((root/'common.sha256').read_bytes()==(original/'common.sha256').read_bytes(), 'changed detector or source')
    require((root/'network').read_text().strip()=='none', 'network mode')
    folder = root/engine/f'w00{rank}'
    settings = folder/'engine-options.txt'
    require(settings.read_bytes()==(prior/engine/f'w00{rank}/engine-options.txt').read_bytes(), 'steering options')
    if engine=='external':
        require(load(root/engine/'configuration.json')==load(prior/engine/'configuration.json'),
                'changed regional Celeritas settings')
    else:
        def profile(path):
            w,h,p,_,other = work(path, rank)
            require(not other,'unexpected staging')
            selects = {key for key in w if key % 65536 < per}
            require(len(selects)==per,'missing event receipts')
            return ({k:w[k] for k in selects},Counter({k:v for k,v in p.items() if k[0] in selects}))
        require(profile(root)==profile(original), 'initial native work or request counts changed')
        raw = {f'contributions-{i}.bin' for i in range(SIZE)}
        require({f.name for f in folder.glob('contributions-*.bin')}==raw,'native raw file set')
        for i in range(per):
            name = f'contributions-{i}.bin'
            require((folder/name).read_bytes()==(original/engine/f'w00{rank}'/name).read_bytes(),
                    'native prefix contribution mismatch')
    old = fingerprint(original/engine/f'w00{rank}/edm4hep.root')
    new = fingerprint(folder/'edm4hep.root')
    for record, n in ((old,per),(new,SIZE)):
        require(len(record['collections'])==37 and not record['duplicate_entries'] and
                set(record['events'])==set(map(str,range(n))), 'fingerprint coverage')
    require(old['collections']==new['collections'] and
            all(new['events'][e]==fields for e,fields in old['events'].items()), 'changed saved prefix')
    return per


if __name__=='__main__':
    capacity(*map(Path,sys.argv[1:]))
