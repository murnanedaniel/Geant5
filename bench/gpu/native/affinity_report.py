"""Reconcile actual process masks, bus IDs, interleaved clocks and the saved outputs."""
import csv
from pathlib import Path
import json
import re
import sys

from affinity import cpu_list
from host_report import digest, group


def main(root, output):
    population = root / 'p3-paired-63114262'
    audit = root / 'p3-edm-63114268'
    table = [l.split() for l in (population / 'map').read_text().splitlines()]
    assert len(table) == len(set(t[0] for t in table)) == len(set(t[1] for t in table)) == 4
    assert all(child['eligible'] for child in group(root, 63114262, 63114268))
    with output.open('w', newline='') as stream:
        w = csv.writer(stream, lineterminator='\n')
        w.writerow(['gpu', 'audit', 'layout', 'native_ms', 'celeritas_ms', 'bus_ids',
                    'domains', 'cpus_per_rank', 'native_manifest', 'external_files'])
        for layout in ('free', 'local', 'physical'):
            case = population / layout
            times = json.loads((case / 'times.json').read_text())
            config = json.loads((case / 'configuration.json').read_text())
            assert len(config) == 4 and all(x['gpu'] and x['uses_rz_map'] for x in config)
            for i, (bus, domain, siblings, cores) in enumerate(table):
                for engine in ['external', 'native']:
                    log = (case / engine / f'w{i}.log').read_text()
                    assert f'G5_CPU_MAP rank={i} pci={bus} domain={domain} layout={layout}' in log
                    allowed, = re.findall(r'^Cpus_allowed_list:\s*(\S+)', log, re.M)
                    expected = {'free': '0-127', 'local': siblings, 'physical': cores}[layout]
                    assert cpu_list(allowed) == cpu_list(expected)
                    if engine == 'native':
                        assert log.count(f'G5_NATIVE_DEVICE pci={bus} ') == 2
            manifest = audit / ('local' if layout == 'free' else layout) / 'large.sha256'
            external = ' '.join(str(f.relative_to(root)) for f in sorted((case / 'external').glob('w00*/edm4hep.root')))
            w.writerow([63114262, 63114268, layout, times['native']['ms_per_event'],
                        times['external']['ms_per_event'], ' '.join(r[0] for r in table),
                        ' '.join(r[1] for r in table), len(cpu_list(expected)), digest(manifest), external])


if __name__ == '__main__':
    main(*map(Path, sys.argv[1:]))
