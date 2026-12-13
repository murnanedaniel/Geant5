"""Compare particle counts by generator event without altering either input file."""
from cpu_replay import RUNS, N, archive, read, summary, require
from pathlib import Path
import numpy as np
import sys


def compare(folder, replay, wp9):
    print('run,raw_ref,raw_inline,raw_filtered,raw_diff_before,raw_diff_after,unsupported,late,reattached,summary_ref,summary_inline,summary_diff,common_offset,largest_offset')
    for run in RUNS:
        reference, old = archive(run, wp9)
        record = read(replay / f'run_{run}/order.json')
        expected = summary(reference, run, record).particles.to_numpy()
        check = np.asarray(read(old / 'window.json')['particles_per_event'])[record['archive_position']]
        require(len(check) == N, 'archive reference counts')
        raw = replay / f'generator/summaries/run_{run}.parquet'
        a = summary(raw, run, record, list(range(N))).particles.to_numpy()
        stats = read(folder / f'{run}.json')
        b = np.asarray(stats['particles_per_event'])
        before = np.asarray(read(folder / f'inline-{run}.json')['particles_per_event'])
        require(len(before) == N and before.sum() == read(replay / f'window-{run}.json')['totals']['particles'],
                'inline count verification')
        require(stats['window_ns'] == 25 and stats['keep_rule'] and stats['events'] == N and
                not stats['event_order'] and not stats['events_moved'] and not stats['events_repeated']
                and stats['particles_in'] == before.sum() and stats['particles_out'] == b.sum()
                and len(b) == N and np.all(b <= before), 'unexpected filter output')
        offset = check - expected
        print(run, check.sum(), before.sum(), b.sum(), np.count_nonzero(before != check),
              np.count_nonzero(b != check), stats['particles_unsupported'], stats['particles_late'],
              stats['particles_reattached'], expected.sum(), a.sum(), np.count_nonzero(a != expected),
              np.count_nonzero(offset == before - a), np.max(np.abs(offset)), sep=',')


if __name__ == '__main__':
    compare(*map(Path, sys.argv[1:]))
