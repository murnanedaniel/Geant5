"""Build four disjoint CPU sets in PCI bus order from the assigned node."""
import os
from pathlib import Path
import subprocess


def cpu_list(value):
    group = set()
    for piece in value.strip().split(','):
        a, b = (piece.split('-') + [piece])[:2]
        group.update(range(int(a), int(b) + 1))
    return group


def main():
    cpus = os.sched_getaffinity(0)
    pci = subprocess.check_output(['nvidia-smi', '--query-gpu=pci.bus_id', '--format=csv,noheader'],
                                  universal_newlines=True).lower().split()
    assert len(set(pci)) == len(pci) == 4
    used = set()
    for address in sorted(pci):
        domain, slot = address.split(':', 1)
        node = int(Path('/sys/bus/pci/devices', f'{int(domain,16):04x}:{slot}', 'numa_node').read_text())
        assert node >= 0
        local = cpu_list(Path(f'/sys/devices/system/node/node{node}/cpulist').read_text()) & cpus
        assert not (used & local)
        used.update(local)
        siblings = {tuple(sorted(cpu_list(Path(f'/sys/devices/system/cpu/cpu{i}/topology/thread_siblings_list')
                                          .read_text()) & local)) for i in local}
        assert len(siblings) == 16 and all(len(s) == 2 for s in siblings)
        cores = sorted(s[0] for s in siblings)
        print(int(slot.split(':')[0], 16), node, ','.join(map(str, sorted(local))), ','.join(map(str, cores)))
    assert used == cpus


if __name__ == '__main__':
    main()
