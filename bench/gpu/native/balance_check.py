"""Reject altered generator streams, vertices, event records, native work or raw contributions."""
import json
from pathlib import Path
import re
import struct
import sys

from balance_plan import check, digest
from stageout_check import read as signatures

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'gate'))
from bitwise import fingerprint


def saved(folder, n):
    data = fingerprint(folder / 'edm4hep.root')
    check(len(data['collections']) == 37 and not data['duplicate_entries'], 'collection or event count')
    check(set(data['events']) == set(map(str, range(n))), 'missing or displaced event')
    return data['events']


def receipt(folder, n):
    raw = (folder / 'balance.bin').read_bytes()
    pos = 0
    for key in range(n):
        event, seed_size, payload_size = struct.unpack_from('<QQQ', raw, pos)
        check(event == key and seed_size > 2 and payload_size >= 6, 'generator record header')
        pos += 24 + seed_size*8
        end = pos + payload_size*8
        vertices, = struct.unpack_from('<Q', raw, pos)
        check(0 < vertices <= payload_size//5 and end <= len(raw), 'vertex record')
        pos += 8
        for _ in range(vertices):
            particles, = struct.unpack_from('<Q', raw, pos+32)
            pos += 40 + particles*32
        check(pos == end, 'vertex record length')
    check(pos == len(raw), 'missing or extra generator receipt')
    return raw


def plan(folder, path, policy, source_hash, seed, threads, n):
    meta = json.loads((folder / 'balance.json').read_text())
    check(meta['policy'] == policy and meta['seed'] == seed and meta['threads'] == threads, 'configuration')
    check(meta['original_sha256'] == source_hash and meta['bytes'] > 0, 'source digest')
    events = meta['events']
    check([r['id'] for r in events] == list(range(n)), 'source event count')
    check(len({r['label'] for r in events}) == n, 'duplicate source label')
    order = list(range(n))
    if policy != 'identity':
        metric = 'score' if policy == 'energy' else 'count'
        order.sort(key=lambda i: (-events[i][metric], i))
        check(meta['staged_sha256'] != source_hash, 'trial did not permute events')
    else:
        check(meta['staged_sha256'] == source_hash, 'identity source changed')
    check(meta['order'] == order, 'schedule mismatch')
    text = path.read_text()
    starts = sorted((int(t), int(i)) for i, t in re.findall(r'G5_BALANCE id=(\d+) start_ns=(\d+)', text))
    check(sorted(i for _, i in starts) == list(range(n)), 'missing event start')
    timing = dict(prepare_s=meta.pop('prepare_s'), changed_slots=sum(i != j for i, j in enumerate(order)))
    for label, wave in [('first', starts[:threads]), ('last', starts[-threads:])]:
        for metric in ('score', 'count'):
            timing[label + '_' + metric] = sum(events[i][metric] for _, i in wave) / len(wave)
    return meta, timing


def pilot(root, source):
    source_hash = digest(source.read_bytes())
    expected = saved(root / 'original', 16)
    records = []
    details = []
    for policy in ('identity', 'energy'):
        folder = root / policy
        meta, run = plan(folder, root / f'{policy}.log', policy, source_hash, 1032, 8, 16)
        details.append(meta['events'])
        records.append(receipt(folder, 16))
        check(saved(folder, 16) == expected, 'CPU output mismatch in ' + policy)
        check('G5_DDSIM_DONE rc=0' in (root / f'{policy}.log').read_text(), 'pilot exit')
    check(details[0] == details[1] and records[0] == records[1], 'CPU seed or vertex mismatch')
    print(json.dumps(dict(events=16, collections=37, generator_sha256=digest(records[0]), exact=True)))


def rank_check(archive, control, trial, reference, report, rank):
    from whole_audit import audit
    policy = (trial / 'balance').read_text().strip()
    check(policy in ('energy', 'count') and (control / 'balance').read_text().strip() == 'identity',
          'wrong arms')
    timing = json.loads((control / 'native/times.json').read_text())
    n, threads = timing['events']//4, timing['threads']
    check(n in (128, 256) and threads == 32, 'wrong event count')
    source = (control / 'common.sha256').read_text().splitlines()[rank].split()[0]
    expected_input = None
    expected_records = None
    layouts = {}
    result = {}
    for engine in ('native', 'external'):
        name = f'w00{rank}'
        anchor = archive / engine / name
        original = saved(anchor, n)
        for root, mode in ((control, 'identity'), (trial, policy)):
            here = root / engine / name
            dest = report / mode
            out = dest / engine / name
            out.mkdir(parents=True)
            (out / 'edm4hep.root').symlink_to(here / 'edm4hep.root')
            log = root / engine / f'w{rank}.log'
            (out / 'log.txt').symlink_to(log)
            meta, timing = plan(here, log, mode, source, 1032 + 2*rank, threads, n)
            check(meta == layouts.setdefault(mode, meta), 'engines saw different source bytes')
            if expected_input is None:
                expected_input = meta['events']
                expected_records = receipt(here, n)
            check(meta['events'] == expected_input, 'different generator event blocks')
            check(receipt(here, n) == expected_records, 'changed engine state or primary vertices')
            check((here / 'engine-options.txt').read_bytes() ==
                  (control / engine / name / 'engine-options.txt').read_bytes(), 'engine settings')
            audit(root, dest, rank, engine, reference)
            check(saved(here, n) == original, f'{engine} {mode} collections differ from original')
            if engine == 'native':
                check(signatures(root, rank)[:3] == signatures(archive, rank)[:3],
                      'native work, process, draw, truth or service counts changed')
                files = {f'contributions-{i}.bin' for i in range(n)}
                for directory in (here, anchor):
                    check({p.name for p in directory.glob('contributions-*.bin')} == files,
                          'missing or unexpected contribution files')
                for filename in files:
                    check((here / filename).read_bytes() == (anchor / filename).read_bytes(),
                          'changed contributions ' + filename)
            result[mode + '_' + engine] = timing
    result.update(events=n, rank=rank, collections=37, generator_sha256=digest(expected_records))
    (report / f'rank-{rank}.json').write_text(json.dumps(result, indent=2)+'\n')


if __name__ == '__main__':
    if sys.argv[1] == 'pilot':
        pilot(*map(Path, sys.argv[2:]))
    elif sys.argv[1] == 'rank':
        rank_check(*map(Path, sys.argv[2:7]), int(sys.argv[7]))
    else:
        raise ValueError('unknown check')
