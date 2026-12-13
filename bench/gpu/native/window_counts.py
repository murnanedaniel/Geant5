"""Compare particle counts by generator event without altering either input file."""
from cpu_replay import RUNS, N, archive, read, summary, require
from pathlib import Path
import numpy as np
import sys


def compare(folder, replay, wp9):
    print('run,reference,inline,filtered,changed_before,changed_after,unsupported,late,reattached')
    for run in RUNS:
        reference, old = archive(run, wp9)
        record = read(replay / f'run_{run}/order.json')
        expected = summary(reference, run, record).particles.to_numpy()
        check = np.asarray(read(old / 'window.json')['particles_per_event'])[record['archive_position']]
        require(np.array_equal(check, expected), 'archive reference counts')
        raw = replay / f'generator/summaries/run_{run}.parquet'
        a = summary(raw, run, record, list(range(N))).particles.to_numpy()
        stats = read(folder / f'{run}.json')
        b = np.asarray(stats['particles_per_event'])
        require(stats['window_ns'] == 25 and stats['keep_rule'] and stats['events'] == N and
                not stats['event_order'] and not stats['events_moved'] and not stats['events_repeated']
                and stats['particles_in'] == a.sum() and stats['particles_out'] == b.sum()
                and len(b) == N and np.all(b <= a), 'unexpected filter output')
        print(run, expected.sum(), a.sum(), b.sum(), np.count_nonzero(a != expected),
              np.count_nonzero(b != expected), stats['particles_unsupported'], stats['particles_late'],
              stats['particles_reattached'], sep=',')


if __name__ == '__main__':
    compare(*map(Path, sys.argv[1:]))
