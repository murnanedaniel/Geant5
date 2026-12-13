"""Stage only data. Verify each byte against the standard Geant4 input tree."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def validate(name):
    part = Path(name)
    require(part.as_posix() == name and not part.is_absolute() and '..' not in part.parts,
            'invalid pathname')
    require(len(part.parts) >= 2 and part.parts[0].startswith(('G4', 'PhotonEvaporation', 'RadioactiveDecay', 'RealSurface')),
            'unexpected Geant4 data folder')
    require(part.suffix.lower() not in {'.py', '.sh', '.sbatch', '.so', '.exe'}, 'unexpected source or binary')
    return part


def inventory(root, restored=False):
    require(root.is_dir(), 'missing data tree')
    paths, aliases = [], []
    def fail(error):
        raise error
    for folder, directories, files in os.walk(root, followlinks=False, onerror=fail):
        for name in directories + files:
            p = Path(folder) / name
            if p.is_symlink():
                # The distribution has one self reference per dataset. No
                # other links are accepted, and traversal never follows them.
                parts = p.relative_to(root).parts
                require(len(parts) == 2 and parts[0] == parts[1] and name in directories and
                        p.resolve(strict=True) == p.parent.resolve(strict=True) and
                        p.samefile(p.parent), 'unexpected dataset alias ' + str(p))
                if restored:
                    require(os.readlink(p) == '.', 'staged alias must stay local')
                aliases.append(parts[0])
            elif name in files:
                require(p.is_file(), 'non-regular input')
                paths.append(validate(p.relative_to(root).as_posix()).as_posix())
    datasets = sorted({p.split('/')[0] for p in paths})
    require(len(datasets) == 12 and sorted(aliases) == datasets, 'Geant4 dataset or alias missing')
    return sorted(paths), datasets


def restore(source, stage, seal):
    require(not any(stage.iterdir()), 'staging path reused')
    manifest = source / 'index.json'
    require(sha(manifest) == seal, 'unverified input manifest')
    index = json.loads(manifest.read_text())
    rows = index['files']
    require(index['size'] <= 4_000_000_000, 'dataset exceeds scratch allowance')
    require(shutil.disk_usage(stage).free > index['size'] + 4_000_000_000, 'scratch headroom')
    pos = 0
    with (source / 'blocks').open('rb') as stream:
        for name, size, expected in rows:
            target = stage / validate(name)
            require(0 <= size <= 1_000_000_000, 'invalid file size')
            pos += size
            require(pos <= index['size'], 'invalid total size')
            target.parent.mkdir(parents=True, exist_ok=True)
            remaining = size
            with target.open('xb') as out:
                while remaining:
                    buf = stream.read(min(1 << 20, remaining))
                    require(buf, 'truncated data source')
                    out.write(buf)
                    remaining -= len(buf)
            target.chmod(0o440)
            require(sha(target) == expected, 'Geant4 data differs ' + name)
        require(pos == index['size'] and not stream.read(1), 'incorrect bundle length')
    aliases = index['self_aliases']
    # Create links only after all regular file writes have finished.
    for name in aliases:
        require(Path(name).name == name and name not in ('', '.', '..'), 'invalid alias')
        (stage / name / name).symlink_to('.', target_is_directory=True)
    require(inventory(stage, True) == ([row[0] for row in rows], aliases), 'different restored inventory')
    print('G5_DATA_VALIDATED files=%d bytes=%d sha256=%s' % (len(rows), pos, seal), flush=True)


def pack(directory, original, stage):
    names, aliases = inventory(original)
    require(shutil.disk_usage(stage).free > 8_000_000_000, 'scratch headroom')
    def fingerprint(name):
        path = original / name
        return name, path.stat().st_size, sha(path)

    with ThreadPoolExecutor(max_workers=12) as pool:
        rows = list(pool.map(fingerprint, names))
    size = sum(record[1] for record in rows)
    require(0 < size <= 4_000_000_000, 'invalid bundle size')
    # Read the reference a second time, independently of the hash pass.
    index = directory / 'index.json'
    blocks = directory / 'blocks'
    with blocks.open('xb') as out:
        for name in names:
            with (original / name).open('rb') as stream:
                shutil.copyfileobj(stream, out, 1 << 20)
    index.write_text(json.dumps(dict(files=rows, size=size, self_aliases=aliases), separators=(',', ':')))
    seal = sha(index)
    restore(directory, stage, seal)
    for path in (blocks, index):
        path.chmod(0o440)
    print('G5_DATA_BLOCKS sha256=' + sha(blocks), flush=True)
    (directory / 'verified').write_text(seal + '\n')
    (directory / 'verified').chmod(0o440)


if __name__ == '__main__':
    if sys.argv[1] == 'pack':
        pack(*map(Path, sys.argv[2:]))
    elif sys.argv[1] == 'restore':
        restore(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4])
    else:
        raise SystemExit('unknown staging mode')
