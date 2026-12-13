"""Prepare a private, content-addressed Slurm submission from committed files."""
import hashlib
import io
from pathlib import Path
import re
import subprocess
import sys
import tarfile

ROOT = Path('/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra')
PROFILE = '0386e724d918bc1d826ca4a6bd7339aef66ec5f1'
# Inspect any new driver and its indirect dependencies before admission.
JOBS = {
    'activity_report', 'affinity', 'balance_build', 'balance_check', 'balance_gpu', 'build',
    'retire_extracts', 'capacity', 'refill_scale', 'check_reader', 'collect_bank', 'connection', 'coupled', 'photon_link', 'coupled_check', 'delivery512',
    'draws', 'extended', 'file_stream', 'long_series', 'gang_data', 'gang', 'hardware_series', 'identical', 'live_schedule', 'long', 'long_check',
    'pgo', 'pgo_train', 'long_compare', 'plates', 'primary', 'draw_probe', 'raw_fields', 'readers', 'search', 'search_check',
    'graph_widths', 'track_influence', 'verify_bank', 'receipt_pair', 'full_files', 'full_files_check', 'concurrency', 'forest', 'series_check', 'feedback', 'precision_chain', 'lane_series', 'search_series', 'variance', 'services', 'setup_series', 'whole_audit', 'whole_cpu', 'whole_gpu', 'workers', 'whole_series',
}
SUFFIXES = {'.sh', '.py', '.sbatch', '.env'}
FILES = ['bench/telemetry/count_engine.cpp', 'bench/bench.py', 'bench/window/production_check.py', 'bench/gpu/random.hh', 'bench/gpu/ceiling/tables.h', 'bench/gpu/ceiling/physics.cuh', 'bench/gpu/native', 'bench/gpu/shower', 'bench/gpu/exact',
         'bench/gate', 'bench/jobs/env_perlmutter.sh', 'bench/jobs/node_setup.sh',
         'stack']


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git(*args):
    return subprocess.check_output(['git', *args])


def store(data, stem, ext):
    path = ROOT / 'submitted' / (stem + '-' + sha(data) + ext)
    if not path.exists():
        with path.open('xb') as out:
            out.write(data)
        path.chmod(0o440)
    if path.is_symlink() or path.read_bytes() != data or path.stat().st_mode & 0o222:
        raise ValueError('unsealed submission ' + str(path))
    return path


def check(text):
    mutable = (r'(?<![a-zA-Z0-9_])bench/|(?:astra|\$A|\$\{A\})/(?:native|wt)(?:\b|/)|'
               r'(?<!github.com/murnanedaniel)/Geant5/|SLURM_SUBMIT_DIR|git (?:checkout|pull|archive)|/driver\.sh\b|'
               r'(?:\$A|\$\{A\})/[^ /"]*\.(?:sh|py|sbatch)\b')
    found = re.search(mutable, text)
    if found:
        raise ValueError('mutable code reference ' + found.group())


def rewrite(name, data):
    if Path(name).suffix not in SUFFIXES:
        return data
    text = data.decode()
    text = text.replace('cd "$A/native"', 'cd "$G5_FROZEN"')
    text = text.replace('git archive "$ref" bench/plugin | tar xf - -C "$O/src" --strip-components=2',
                        'cp -r "$G5_FROZEN/profile/." "$O/src/" && chmod -R u+w "$O/src"')
    text = text.replace('cp bench/gpu/native/golden_pair.sh "$root/driver.sh"\n', '')
    text = text.replace('"$root/driver.sh"', '"$G5_FROZEN/pkg/gpu/native/golden_pair.sh"')
    text = text.replace('git rev-parse HEAD > "$O/version"', 'echo "$G5_GIT_COMMIT" > "$O/version"')
    text = text.replace('bench/', 'pkg/')
    if name.startswith('pkg/gpu/native/') and name.endswith('.sbatch') and Path(name).stem in JOBS:
        check(text)
        if 'cd "$G5_FROZEN"' not in text:
            raise ValueError('no private root ' + name)
    elif not name.endswith('.sbatch'):
        check(text)
    return text.encode()


def archive(commit):
    files = {}
    for version, paths, prefix in [(commit, FILES, ''), (PROFILE, ['bench/plugin'], 'profile/')]:
        with tarfile.open(fileobj=io.BytesIO(git('archive', version, *paths))) as tree:
            for item in tree:
                if item.isdir():
                    continue
                if not item.isfile() or '..' in Path(item.name).parts or item.name.startswith('/'):
                    raise ValueError(item.name)
                name = (prefix + item.name[len('bench/plugin/'):] if prefix
                        else re.sub('^bench/', 'pkg/', item.name))
                if name.endswith('.sbatch') and name not in {'pkg/gpu/native/' + s + '.sbatch' for s in JOBS}:
                    continue
                if name.endswith('.sh') and not name.startswith('pkg/jobs/') and name not in {
                        'pkg/gpu/shower/live_build.sh', 'pkg/gpu/native/golden_pair.sh', 'pkg/gpu/native/whole.sh', 'pkg/gpu/native/coupled.sh',
                        'pkg/gpu/native/balance.sh', 'pkg/gpu/native/collect_bank.sh',
                        'stack/run_in_image.sh', 'stack/env.sh', 'pkg/gpu/exact/build.sh'}:
                    continue
                if name == 'pkg/gpu/native/freeze.py':
                    continue
                data = rewrite(name, tree.extractfile(item).read())
                files[name] = (data, 0o550 if item.mode & 0o111 else 0o440)
    return files


def freeze_reco(files, commit):
    # No ColliderML files enter Geant5. Package the pinned reconstruction
    # dependency only in the private, read-only job archive.
    sha1 = '8e27d4c3dfddd14c4b2ff91989fbce837ba5d9a3'
    dependency = ROOT.parents[1] / 'wp3' / 'cml'
    data = git('-C', str(dependency), 'archive', sha1, 'scripts', 'backend',
               'configs_production/hard_scatter/ttbar/v23')
    with tarfile.open(fileobj=io.BytesIO(data)) as tree:
        for item in tree:
            if item.isdir():
                continue
            if not item.isfile() or '..' in Path(item.name).parts or item.name.startswith('/'):
                raise ValueError(item.name)
            name = 'collider/' + item.name
            files[name] = (tree.extractfile(item).read(), 0o550 if item.mode & 0o111 else 0o440)
    if sha(files['collider/scripts/cli/setup_container_env.sh'][0]) != (
            '7fb4d26110783b8592d6d597f0b9689ec182cbd344efb7c668f6cbe8f08161c3'):
        raise ValueError('reconstruction setup differs from the CPU production')
    for script in ('make_config.py','stage.py','cpu_wrap.py'):
        dest = 'pkg/chain/' + script
        source = git('show', commit + ':bench/chain/' + script)
        if script == 'stage.py':
            # The private dependency has no Git metadata. Record its
            # actual object ID without asking an unrelated worktree.
            key = b'subprocess.check_output(["git", "-C", a.cml_repo, "rev-parse", "HEAD"]).decode().strip()'
            mount = b'"%s:%s" % (cache_dir, cache_dir)'
            if source.count(key)!=1 or source.count(mount)!=1:
                raise ValueError('unexpected stage launcher')
            source = source.replace(key,repr(sha1).encode())
            source = source.replace(mount,b'"%s:%s:ro" % (cache_dir, cache_dir)')
        source = source.replace(b"bench/chain/", b"pkg/chain/")
        check(source.decode())
        files[dest] = (source,0o440)


def freeze(job):
    if Path.cwd() != ROOT / 'native' or job not in {s + '.sbatch' for s in JOBS}:
        raise ValueError('driver outside audited set')
    commit = git('rev-parse', 'HEAD').decode().strip()
    if git('status', '--porcelain', '--', *FILES):
        raise ValueError('commit the source before freezing')
    files = archive(commit)
    if job in ('full_files.sbatch','collect_bank.sbatch'):
        # GPFS management commands are available on the login node only.
        snapshot = subprocess.check_output(['showquota','-N','-C','m4958'])
        row, = [r.split() for r in snapshot.decode().splitlines() if r.split()[:1]==['m4958']]
        if int(row[2])-int(row[1]) < 500 or int(row[5])-int(row[4]) < 40000:
            raise ValueError('insufficient project headroom for full inputs')
        files['quota.txt'] = (snapshot,0o440)
    if job == 'precision_chain.sbatch':
        freeze_reco(files, commit)
    if job == 'pgo.sbatch':
        # Keep the exact source, headers and plugin transform that produced
        # the counters, independent of later reader development.
        generator = 'd33d740a946cf3bebe042a7c56a6744bcba9d50c'
        git('merge-base', '--is-ancestor', generator, commit)
        old = archive(generator)
        def compiled(name):
            return (name.startswith('pkg/gpu/') and
                    (Path(name).suffix in {'.hh', '.h', '.inc', '.cuh', '.cpp'} or
                     name == 'pkg/gpu/shower/live_patch.py'))
        files = {k: v for k, v in files.items() if not compiled(k)}
        files.update({k: v for k, v in old.items() if compiled(k)})
    if job == 'coupled.sbatch':
        # The hybrid host pilot uses the exact header shared by the
        # CPU record of 63121311 and the native reader of 63121334.
        source = '19b6f54c4e809499f8821d6946e3cf8d487551f0'
        git('merge-base', '--is-ancestor', source, commit)
        header = 'bench/gpu/native/common_turns.hh'
        files[header.replace('bench/', 'pkg/')] = (git('show', source+':'+header), 0o440)
    if job in ('draws.sbatch', 'coupled.sbatch', 'photon_link.sbatch', 'draw_probe.sbatch'):
        steering = 'stack/ddsim_golden.py'
        data, mode = files[steering]
        marker = b'        sim.action.event = ("G5BenchEventAction/G5Event", {})'
        if data.count(marker) != 1:
            raise ValueError('unexpected steering')
        action = b"""
        if os.getenv("G5_PRIMARY_PILOT"):
            sim.action.event = ("G5PrimaryEvent/DrawEvent", {})
            sim.action.track = ("G5PrimaryTrack/DrawTrack", {})"""
        if job == 'draw_probe.sbatch':
            action += b'\n            sim.action.step = ("G5DrawStep/DrawStep", {})'
        data = data.replace(marker, marker + action)
        check(data.decode())
        files[steering] = (data, mode)
    # Include every direct whole-event launcher, plus the one wrapper
    # which invokes the worker and gang drivers indirectly.
    key = 'pkg/gpu/native/' + job
    driver = files[key][0].decode()
    regional = ('pkg/gpu/native/whole.sh' in driver or
                job in ('plates.sbatch', 'whole_series.sbatch'))
    if regional:
        steering = 'stack/ddsim_golden.py'
        data, mode = files[steering]
        marker = b'            def setup_em_settings(kernel):'
        if data.count(marker) != 1:
            raise ValueError('unexpected EM setup')
        action = b"""
                if os.getenv("G5_EARLY_PLATES") == "1":
                    from DDG4 import DetectorConstruction
                    dc = DetectorConstruction(kernel, "G5PlateSetup/G5PlateSetup")
                    kernel.detectorConstruction().add(dc)"""
        data = data.replace(marker, marker + action)
        check(data.decode())
        files[steering] = (data, mode)
        if job in ('receipt_pair.sbatch', 'graph_widths.sbatch'):
            # Actual steering bytes of full-file control 63123874.
            if sha(data) != '2f320dddbe1587cf346f36a5ed93fa2105e27b3fd6f44f7a4544fe8d39445968':
                raise ValueError('regional DD4hep initialization differs from control')
    if job in ('receipt_pair.sbatch', 'graph_widths.sbatch') and not regional:
        raise ValueError('missing regional setup')
    directives = '\n'.join(line for line in driver.splitlines() if line.startswith('#SBATCH '))
    if '--deadline=2026-12-16T05:50:00' not in directives:
        raise ValueError('missing deadline')
    buf = io.BytesIO()
    manifest = []
    with tarfile.open(fileobj=buf, mode='w') as bundle:
        for name, (data, mode) in sorted(files.items()):
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(data), mode
            bundle.addfile(info, io.BytesIO(data))
            if Path(name).suffix in SUFFIXES:
                alias = name + '-' + sha(data)
                target = tarfile.TarInfo(alias)
                target.type, target.linkname, target.mode = tarfile.LNKTYPE, name, mode
                bundle.addfile(target)
                manifest.append(sha(data) + '  ' + alias)
    pack = buf.getvalue()
    # These single-node programs already resolve every durable input
    # and result via the absolute work directory. Only their sealed
    # extraction is temporary. Retain the archive and manifest on CFS.
    local = job in ('retire_extracts.sbatch', 'extended.sbatch', 'file_stream.sbatch','delivery512.sbatch','build.sbatch','check_reader.sbatch')
    if local and len(pack)>32*1024*1024:
        raise ValueError('large temporary code extraction')
    where = '/tmp' if local else str(ROOT)
    path = store(pack, 'code', '.tar')
    listing = store(('\n'.join(manifest) + '\n').encode(), 'scripts', '.sha256')
    body = f'''#!/bin/bash
{directives}
set -euo pipefail
umask 027
export G5_GIT_COMMIT={commit} PYTHONDONTWRITEBYTECODE=1
export G5_FROZEN="{where}/frozen-{sha(pack)}-$SLURM_JOB_ID"
mkdir "$G5_FROZEN"
cd "$G5_FROZEN"
echo "{sha(pack)}  {path}" | sha256sum -c -
echo "{sha(listing.read_bytes())}  {listing}" | sha256sum -c -
tar xf "{path}"
sha256sum -c --quiet "{listing}"
chmod -R a-w "$G5_FROZEN"
exec bash "{key}-{sha(files[key][0])}" "$@"
'''
    check(body)
    return store(body.encode(), Path(job).stem, '.sbatch')


if __name__ == '__main__':
    print(freeze(sys.argv[1]))
