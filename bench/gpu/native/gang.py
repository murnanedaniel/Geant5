"""Start four independent simulations in one already verified image."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def require(ok, message):
    if not ok:
        raise ValueError(message)


def run(engine, arguments):
    parent = Path.cwd().parent
    require(engine in ('native', 'external') and parent.name == engine, 'wrong engine')
    require(Path.cwd().name == 'w000', 'unexpected initial rank')
    base = Path(__file__).resolve().parents[3]
    steering = str(base / 'stack/ddsim_golden.py')
    native = engine == 'native'
    overlap = (parent.parent / 'startup').read_text().strip() == 'overlap'
    drivers = [steering]
    if native and overlap:
        drivers.insert(0, str(Path(__file__).resolve().with_name('start_service.py')))
    require(arguments[:len(drivers)] == drivers, 'unexpected executable')
    args = arguments[len(drivers):]
    expected = {'--seed': '1032', '--threads': '32', '--events': '128',
                '--input': '/pscratch/sd/d/danieltm/geant5_gate/ref/input/1032.hepmc',
                '--output': str(Path.cwd() / 'edm4hep.root'),
                '--bench-json': str(Path.cwd() / 'bench.json')}
    for key, value in expected.items():
        require(args.count(key) == 1 and args[args.index(key)+1] == value, 'unexpected ' + key)
    require(os.environ['CUDA_VISIBLE_DEVICES'] == '0', 'invalid GPU configuration')
    require(os.environ['GEANT4_DATA_DIR'] == '/g4data', 'invalid dataset mount')
    if native:
        require(os.environ['G5_SHOWER_SEED'] == '1032', 'wrong seed')
    else:
        require(os.environ['G5_EARLY_PLATES'] == '1', 'missing regional setup')
    options = (Path.cwd() / 'engine-options.txt').read_bytes()
    records, pending = [], []
    try:
        for i in range(4):
            seed = 1032 + 2*i
            folder = parent / f'w00{i}'
            if i:
                folder.mkdir()
                (folder / 'engine-options.txt').write_bytes(options)
            argv = args.copy()
            for k, value in (('--seed', str(seed)),
                             ('--input', str(Path(expected['--input']).with_name(f'{seed}.hepmc'))),
                             ('--output', str(folder / 'edm4hep.root')),
                             ('--bench-json', str(folder / 'bench.json'))):
                argv[argv.index(k)+1] = value
            env = os.environ.copy()
            env['PWD'] = str(folder)
            changes = {'CUDA_VISIBLE_DEVICES': str(i)}
            if native:
                changes['G5_SHOWER_SEED'] = str(seed-i)
            # Keep the recorded settings and the effective settings identical.
            terms = env['G5_RUN_ENV'].split()
            for key, value in changes.items():
                before = key + '=' + env[key]
                require(terms.count(before) == 1, 'invalid variable ' + key)
                terms[terms.index(before)] = key + '=' + value
                env[key] = value
            env['G5_RUN_ENV'] = ' '.join(terms)
            command = [sys.executable, *drivers, *argv]
            with (parent / f'w{i}.log').open('xb') as log:
                before = time.monotonic()
                proc = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT,
                                        stdin=subprocess.DEVNULL, cwd=folder, env=env)
                pending.append(proc)
            records.append(dict(pid=proc.pid, rank=i, seed=seed, device=i, begin=before,
                                base=seed-i if native else None, args=argv))
    finally:
        # A partial launch never detaches a worker or loses the exit status.
        status = [p.wait() for p in pending]
    require(status == [0]*4 and len({r['pid'] for r in records}) == 4, 'rank failure')
    (parent / 'gang.json').write_text(json.dumps(dict(ranks=records, joined=time.monotonic(),
                                                      status=status), indent=2) + '\n')


if __name__ == '__main__':
    run(sys.argv[1], sys.argv[2:])
