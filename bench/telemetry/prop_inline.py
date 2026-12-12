#!/usr/bin/env python3
"""Own code of the propagator and the locator, split by inlined function (docs/benchmarks/zero_field_propagator.md).

  prop_inline.py RAW.txt.xz INL.txt.xz

RAW and INL are the stacks of one perf recording without and with inline frames, as cascade_replay_profile.sh writes them
(pool_raw.txt.xz and pool_inl.txt.xz); the two files hold the same samples in the same order. A sample is own code of a class when
the leaf of RAW, the function that ran, is a member of G4PropagatorInField or G4MultiLevelLocator. Its inline chain in INL, from
the leaf up to that member, tells which inlined function ran. A sample counts as a copy when any function of that chain is one of the copy constructor and operator= of
G4FieldTrack and operator= of G4ChargeState. node-ms are shares of all samples times 80.
"""
import collections, lzma, re, sys

CLASSES = {"propagator": "G4PropagatorInField::", "locator": "G4MultiLevelLocator::"}
COPY = re.compile(r"^(G4FieldTrack::G4FieldTrack|G4FieldTrack::operator=|G4ChargeState::operator=)$")


def samples(path):
    cur = []
    for line in lzma.open(path, "rt", errors="replace"):
        if not line.strip():
            if cur:
                yield cur
                cur = []
            continue
        body = line.strip().split(None, 1)
        cur.append((body[1] if len(body) > 1 else body[0]).rsplit(" (", 1)[0])
    if cur:
        yield cur


def name(frame):
    return re.sub(r"\(.*", "", frame)


def main():
    raw, inl = sys.argv[1], sys.argv[2]
    n = 0
    own = collections.Counter()
    by = {k: collections.Counter() for k in CLASSES}
    for r, i in zip(samples(raw), samples(inl)):
        n += 1
        for k, t in CLASSES.items():
            if not r[0].startswith(t):
                continue
            own[k] += 1
            chain = []
            for f in i:
                chain.append(name(f))
                if f.startswith(t):
                    break
            leaf = chain[0]
            copy = any(COPY.match(f) for f in chain)
            by[k]["copy" if copy else "own line" if leaf.startswith(t) else "other inlined"] += 1
    print("samples %d" % n)
    for k in CLASSES:
        print("%s: own code %d samples, %.2f node-ms" % (k, own[k], own[k] / n * 80))
        for part, v in by[k].most_common():
            print("  %-14s %5d  %5.1f%%  %.2f node-ms" % (part, v, 100 * v / own[k], v / n * 80))
    c = sum(by[k]["copy"] for k in CLASSES)
    print("copies of the field track, both classes: %d samples, %.2f node-ms" % (c, c / n * 80))


if __name__ == "__main__":
    main()
