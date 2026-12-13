"""Run the unchanged golden steering with an ordinal restore immediately before its event seeder."""
import ctypes
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import time

from balance_plan import check, prepare


def run(steering, policy, args):
    spec = importlib.util.spec_from_file_location('golden', steering)
    golden = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(golden)
    opts = golden.parse_args(args)
    check(opts.input and not opts.gun and not opts.skip and opts.events > 0 and opts.threads > 1,
          'expected one full input and threaded prefix')
    check(opts.bench_json and not opts.no_vertex_smearing and not opts.em_source, 'unsupported source options')
    with tempfile.TemporaryDirectory(dir='/tmp', prefix='g5balance-') as tmp:
        staged = Path(tmp) / Path(opts.input).name
        start = time.monotonic()
        plan = prepare(opts.input, staged, opts.events, policy)
        plan.update(seed=opts.seed, threads=opts.threads, prepare_s=time.monotonic()-start)
        with Path('balance.json').open('x') as report:
            json.dump(plan, report, indent=1)
        # Use the original helper to construct the official seed action, including
        # its seed property. Preserve every original action and their relative order.
        import DDSim.DD4hepSimulation
        from DDSim.Helper.Random import Random
        original = Random.addEventSeed

        def ordered(self, ddg4, kernel, readers, others):
            actions = original(self, ddg4, kernel, readers, others)
            check(len(readers) == 1 and actions and actions[0] is readers[0] and
                  len(actions) == len(others) + 2, 'unrecognized event seed sequence')
            actions.insert(1, ddg4.GeneratorAction(kernel, 'G5RestoreOrdinal/G5RestoreOrdinal'))
            actions.insert(3, ddg4.GeneratorAction(kernel, 'G5AfterSeed/G5AfterSeed'))
            return actions

        Random.addEventSeed = ordered
        build = golden.build
        library = ctypes.CDLL('libG5Balance.so', mode=ctypes.RTLD_GLOBAL)
        library.g5_balance_configure.argtypes = (ctypes.POINTER(ctypes.c_int), ctypes.c_int)
        library.g5_balance_finish.argtypes = (ctypes.c_char_p,)
        values = (ctypes.c_int * opts.events)(*plan['order'])
        check(library.g5_balance_configure(values, opts.events) == 0, 'plugin configuration')

        def configured(a):
            check(a.input == opts.input and a.seed == plan['seed'] and a.events == len(values),
                  'steering arguments changed')
            a.input = str(staged)
            sim = build(a)
            check(sim.random.enableEventSeed and int(sim.random.seed) == opts.seed, 'event seeding disabled')
            sim.action.event = ('G5BalanceVertex/G5BalanceVertex', {})
            return sim

        golden.build = configured
        check(golden.main(args) == 0, 'simulation failed')
        check(library.g5_balance_finish(b'balance.bin') == 0, 'missing generation records')


if __name__ == '__main__':
    run(sys.argv[1], sys.argv[2], sys.argv[3:])
