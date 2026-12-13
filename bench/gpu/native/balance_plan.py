"""Make a byte-preserving permutation of the requested prefix of a single HepMC file."""
from hashlib import sha256
import math
from pathlib import Path
import re


def check(ok, what):
    if not ok:
        raise ValueError(what)


def digest(data):
    return sha256(data).hexdigest()


def estimate(block, offset):
    # Fixed source-only ordering heuristic. No simulation result enters this function.
    unit = None
    count = visible_mev = 0
    for line in block.splitlines():
        if line.startswith(b'U '):
            unit = {b'GEV': 1000, b'MEV': 1}[line.split()[1].upper()]
        if not line.startswith(b'P '):
            continue
        row = line.split()
        if int(row[offset + 5]) != 1:
            continue
        pid = abs(int(row[offset - 1]))
        if pid in (12, 14, 16):
            continue
        check(unit is not None, 'missing event momentum units')
        px, py, pz, energy, mass = map(float, row[offset:offset+5])
        check(all(map(math.isfinite, (px, py, pz, energy, mass))), 'nonfinite particle')
        # Reject beam remnants from the work estimate only. Every byte is transported.
        if abs(pz) > 10 * math.hypot(px, py):
            continue
        count += 1
        if pid != 13:
            visible_mev += max(0, round((energy - max(mass, 0)) * unit))
    return count, visible_mev


def split(data, n):
    starts = []
    for match in re.finditer(rb'^E ', data, re.M):
        starts.append(match.start())
        if len(starts) == n + 1:
            break
    check(len(starts) >= n > 0, 'short source file')
    header = data[:starts[0]]
    formats = {b'HepMC::Asciiv3-': 4, b'HepMC::IO_GenEvent-': 3}
    (tag, offset), = [(k, v) for k, v in formats.items() if k + b'START_EVENT_LISTING' in header]
    footer = data.rfind(tag + b'END_EVENT_LISTING')
    check(footer > starts[-1], 'missing HepMC footer')
    if len(starts) == n:
        starts.append(footer)
    blocks = [data[i:j] for i, j in zip(starts, starts[1:])]
    return header, blocks, data[starts[-1]:], offset


def prepare(source, output, n, policy):
    check(policy in ('identity', 'energy', 'count'), 'invalid schedule')
    original = Path(source).read_bytes()
    header, blocks, suffix, offset = split(original, n)
    details = []
    for i, block in enumerate(blocks):
        count, energy = estimate(block, offset)
        details.append(dict(id=i, label=int(block.split(b'\n', 1)[0].split()[1]),
                            sha256=digest(block), count=count, mev=energy,
                            score=energy + 1000 * count))
    check(len({r['label'] for r in details}) == n, 'duplicate HepMC event labels')
    order = list(range(n))
    if policy != 'identity':
        metric = 'score' if policy == 'energy' else 'count'
        order.sort(key=lambda i: (-details[i][metric], i))
        check(order != list(range(n)), 'no event moved')
    with output.open('xb') as stream:
        stream.write(header)
        for i in order:
            stream.write(blocks[i])
        stream.write(suffix)
    # Reparse the actual file given to DDG4. Test each whole event rather than a feature hash.
    staged = output.read_bytes()
    out_header, chunks, out_suffix, fmt = split(staged, n)
    check(header == out_header and suffix == out_suffix and offset == fmt, 'file envelope')
    check(sorted(order) == list(range(n)), 'invalid inverse')
    for j, i in enumerate(order):
        check(chunks[j] == blocks[i], f'changed source event {i}')
    check(policy != 'identity' or original == staged, 'identity file changed')
    return dict(policy=policy, original_sha256=digest(original), staged_sha256=digest(staged),
                bytes=len(staged), events=details, order=order)
