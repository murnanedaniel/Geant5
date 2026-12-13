"""Archive individual scored arms of a frozen multi-program GPU allocation."""
import csv
import hashlib
import re
import statistics
import subprocess
import sys
from pathlib import Path

from bank_report import copy
from fresh_report import report


def collect(root, dest, job):
    assert job.isdigit()
    job_state = subprocess.check_output(
        ['sacct', '-nXP', '-o', 'JobID,State,ExitCode', '-j', job], universal_newlines=True)
    assert job_state.strip() in (job+'|COMPLETED|0:0', job+'|FAILED|1:0'), job_state
    series = root / ('p3-series-'+job)
    target = dest / job
    copy(series / 'roster', target)
    if (series / 'programs.sha256').is_file():
        copy(series / 'programs.sha256', target)
    seen = set()
    failures = 0
    for entry in (series / 'roster').read_text().splitlines():
        build, mode, *_ = entry.replace(':', ' ').split()
        assert build.isdigit() and re.fullmatch('[a-z0-9]+', mode) and mode not in seen
        seen.add(mode)
        label = job + '-' + mode
        directory = root / ('p3-scale-' + label)
        status = series / (mode+'.status')
        copy(status, target)
        copy(series / (mode+'.out'), target)
        rc = int(status.read_text())
        row = dict(job=job, arm=mode, build=build, rc=rc, schedule='', passes='', events='',
                   minimum='', median='', maximum='', trials='', log_sha256='')
        for name in ('exit_code', 'log', 'programs', 'assignment.csv', 'mapping.csv', 'prefix.csv',
                     'hashes.sha256', 'output.sha256'):
            file = directory / name
            if file.is_file() and file.stat().st_size:
                copy(file, target / mode)
        if rc:
            failures += 1
            yield row
            continue
        hashes = directory / 'output.sha256'
        listed = set()
        for line in hashes.read_text().splitlines():
            digest, file = line.split()
            assert re.fullmatch(r'[a-z0-9_.]+', file) and file not in listed
            assert hashlib.sha256((directory / file).read_bytes()).hexdigest() == digest
            listed.add(file)
            if file == 'log':
                row['log_sha256'] = digest
        assert {'stream.csv', 'rates.csv', 'assignment.csv', 'log'} <= listed
        copy(series / (mode+'.report'), target)
        for name in ('stream.csv', 'rates.csv'):
            copy(directory / name, target / mode)
        size = len((directory / 'assignment.csv').read_text().splitlines()) - 1
        clocks = report(directory)
        for (schedule, passes), data in clocks.items():
            trials = data[1:]
            assert len(trials)==5
            yield dict(row, events=size, passes=passes, schedule=schedule, trials=len(trials),
                       minimum=min(trials), median=statistics.median(trials), maximum=max(trials))
    assert bool(failures) == ('|FAILED|' in job_state)


if __name__=='__main__':
    base, folder = map(Path,sys.argv[1:3])
    for job in sys.argv[3:]:
        rows = list(collect(base,folder,job))
        assert rows
        with (folder / job / 'series.csv').open('w',newline='') as stream:
            out=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator='\n')
            out.writeheader()
            out.writerows(rows)
