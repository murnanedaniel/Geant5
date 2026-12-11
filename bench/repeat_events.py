#!/usr/bin/env python3
"""Write a HepMC3 ascii file with the events of another one repeated, numbered from 0 on.

  python3 bench/repeat_events.py <in.hepmc3> <out.hepmc3> <times>

For pools with more events per process than the golden file has: every process still simulates the same mix of events.
"""
import sys


def main():
    source, dest, times = sys.argv[1], sys.argv[2], int(sys.argv[3])
    header, events = [], []
    with open(source) as f:
        for line in f:
            if line.startswith("E "):
                events.append([line])
            elif line.startswith("HepMC::Asciiv3-END"):
                break
            else:
                (events[-1] if events else header).append(line)
    n = 0
    with open(dest, "w") as f:
        f.writelines(header)
        for _ in range(times):
            for event in events:
                e, _, rest = event[0].split(" ", 2)
                f.write("%s %d %s" % (e, n, rest))
                f.writelines(event[1:])
                n += 1
        f.write("HepMC::Asciiv3-END_EVENT_LISTING\n")
    print("%d events of %s written %d times to %s: %d events" % (len(events), source, times, dest, n))


if __name__ == "__main__":
    main()
