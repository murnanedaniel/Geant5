"""Compare the full training prefix to the ordinary native Geant5 reader."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'gate'))
from bitwise import fingerprint


def verify(path, previous, rank):
    worker = f'native/w00{rank}'
    log = (path / f'native/w{rank}.log').read_text()
    assert 'G5_DDSIM_DONE rc=0' in log and 'lost_links=0' in log
    assert 'profiling error' not in log and log.count('G5_RESUME_TRUTH recovered=') == 16
    current, control = [fingerprint(d / worker / 'edm4hep.root') for d in (path, previous)]
    for x, count in [(current, 16), (control, 128)]:
        assert len(x['collections']) == 37 and not x['duplicate_entries']
        assert set(x['events']) == set(map(str, range(count)))
    assert all(control['events'][e] == data for e, data in current['events'].items())
    assert {f.name for f in (path / worker).glob('contributions-*.bin')} == {
        f'contributions-{i}.bin' for i in range(16)}
    for i in range(16):
        file = f'contributions-{i}.bin'
        assert (path / worker / file).read_bytes() == (previous / worker / file).read_bytes()
    print('identical development prefix', rank, 16, 37)


if __name__ == '__main__':
    verify(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]))
