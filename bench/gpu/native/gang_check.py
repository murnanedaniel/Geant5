"""Check full event launch assignments and separate staging from actual process time."""
import hashlib
import json
from pathlib import Path
import sys

from stageout_check import read, require


def load(path):
    return json.loads(path.read_text())


def compare(control, trial):
    require(control.name == 'p3-whole-63119977', 'expected audited regional reference')
    for name in ('scope', 'first_run', 'policy', 'setup', 'target', 'common.sha256',
                 'device.sha256', 'early.sha256'):
        require((control / name).read_bytes() == (trial / name).read_bytes(), 'changed ' + name)
    mode = (trial / 'gang').read_text().strip()
    require(mode in ('original', 'single', 'warm', 'staged'), 'unexpected launch mode')
    require(trial.name.endswith('-' + mode), 'wrong label')
    warm = mode in ('warm', 'staged')
    require((trial / 'startup').read_text().strip() == ('overlap' if warm else 'normal'), 'service mode')
    order = (trial / 'order').read_text().splitlines()
    require(sorted(order) == ['external', 'native'], 'engine coverage')
    result = dict(mode=mode, order=order)
    last = 0
    for engine in order:
        folder = trial / engine
        clock = load(folder / 'times.json')
        start, launch, end = [int((folder / file).read_text()) for file in ('start', 'launch', 'end')]
        require(clock['threads'] == 32 and clock['events'] == 512 and clock['engine'] == engine, 'trial size')
        require(last < start <= launch < end, 'arm overlap')
        last = end
        duration = (end - start) * 1.e-9
        loop = max(clock['last']) - min(clock['first'])
        require(abs(duration*1000/512 - clock['startup_through_exit_ms_per_event']) < 1.e-6,
                'outer clock omits staging')
        require(abs(loop*1000/512 - clock['ms_per_event']) < 1.e-6, 'wrong loop clock')
        details = result[engine] = dict(total_s=duration, loop_s=loop, staging_s=(launch-start)*1.e-9)
        if mode == 'staged':
            job, seal = (folder / 'stage').read_text().split()
            require(job.isdigit(), 'invalid data job')
            packed = trial.parent / ('p3-gangdata-' + job)
            index = packed / 'index.json'
            require(seal == (packed / 'verified').read_text().strip() == hashlib.sha256(index.read_bytes()).hexdigest(),
                    'Geant4 dataset seal')
            require(result.setdefault('dataset', [job, seal]) == [job, seal], 'engines used different datasets')
            data = load(index)
            message = 'G5_DATA_VALIDATED files=%d bytes=%d sha256=%s' % (len(data['files']), data['size'], seal)
            require((folder / 'stage.log').read_text().strip() == message, 'staging receipt')
        else:
            require(not (folder / 'stage').exists(), 'unexpected staging')
        if engine == 'external':
            require(load(folder / 'configuration.json') == load(control / engine / 'configuration.json'),
                    'Celeritas changed configuration')
        info = None
        if mode != 'original':
            info = load(folder / 'gang.json')
            require(len(info['ranks']) == 4 and info['status'] == [0]*4, 'missing worker')
            require(len({r['pid'] for r in info['ranks']}) == 4, 'shared PID')
            before = min(r['begin'] for r in info['ranks'])
            first, final = min(clock['first']), max(clock['last'])
            require(0 < info['joined']-before <= duration and before < first < final <= info['joined'],
                    'worker timing coverage')
            details.update(before_first_s=first-before, after_last_s=info['joined']-final,
                           outside_worker_s=duration-(info['joined']-before))
        for rank in range(4):
            name = f'w00{rank}'
            worker = folder / name
            options = (worker / 'engine-options.txt').read_text().splitlines()
            require(options == (control / engine / name / 'engine-options.txt').read_text().splitlines(),
                    'different engine options')
            if info:
                r = info['ranks'][rank]
                seed = 1032 + 2*rank
                require(r['rank'] == r['device'] == rank and r['seed'] == seed, 'run assignment')
                require(r['base'] == (seed-rank if engine == 'native' else None), 'stream assignment')
                require(r['begin'] < clock['first'][rank] < clock['last'][rank] <= info['joined'], 'rank clock')
                require(r['args'] == [
                    '--input', f'/pscratch/sd/d/danieltm/geant5_gate/ref/input/{seed}.hepmc',
                    '--output', str(worker / 'edm4hep.root'), '--bench-json', str(worker / 'bench.json'),
                    '--events', '128', '--threads', '32', '--seed', str(seed), '--ui', '/run/eventModulo~1',
                    '--late-limit', '25.5', '--late-finish', 'hit', '--readout-window', '25',
                    '--em-settings', 'deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3', *options], 'steering')
            if engine == 'native':
                require(read(control, rank)[:3] == read(trial, rank)[:3], 'changed requests, histograms or truth')
                require({p.name for p in worker.glob('contributions-*.bin')} ==
                        {f'contributions-{i}.bin' for i in range(128)}, 'missing or extra raw files')
    return result


if __name__ == '__main__':
    print(json.dumps(compare(Path(sys.argv[1]), Path(sys.argv[2])), indent=2))
