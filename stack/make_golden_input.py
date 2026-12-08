#!/usr/bin/env python3
"""Cut the golden generator input: the first N events of a HepMC3 ASCII file.

The golden unit needs a fixed, checksummed input so that Geant4 is measured apart from
event generation. The golden file itself is published: get it with
stack/fetch_golden_input.sh, which also verifies the checksum. This tool is for cutting a
new input from another generator file. This tool copies the header and the first N events of a source file
and prints the SHA-256 of the result. It reads text only and needs no HepMC library.

Example:
  stack/make_golden_input.py --source events.hepmc --events 1024 --out ttbar_pu0_1024.hepmc3
"""
import argparse
import hashlib

END = "HepMC::Asciiv3-END_EVENT_LISTING\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", required=True)
    ap.add_argument("--events", type=int, required=True)
    ap.add_argument("--skip", type=int, default=0, help="events to skip before the first one kept")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    seen = 0
    kept = 0
    sha = hashlib.sha256()
    with open(a.source, "r") as src, open(a.out, "w") as dst:
        def put(line):
            dst.write(line)
            sha.update(line.encode())
        in_header = True
        keep = False
        for line in src:
            if line.startswith("E "):
                in_header = False
                seen += 1
                keep = a.skip < seen <= a.skip + a.events
                if seen > a.skip + a.events:
                    break
                if keep:
                    kept += 1
            elif line.startswith("HepMC::Asciiv3-END"):
                break
            if in_header or keep:
                put(line)
        put(END)
    if kept != a.events:
        raise SystemExit("source has only %d events after skipping %d, wanted %d" % (kept, a.skip, a.events))
    print("%s  %s  (%d events)" % (sha.hexdigest(), a.out, kept))


if __name__ == "__main__":
    main()
