#!/usr/bin/env python3
"""Shares of the event-loop samples of a stage after Geant4, from the stacks that fold_chain.py wrote.

    chain_groups.py <digi|pandora|window> <stacks.tsv.gz>

The first group whose pattern is on the stack takes the sample, so the shares add up to 100%. The last lines give the
share of compiled code that a rebuild of ACTS, or of Pandora and the k4 packages, would touch (idea R03), by leaf.
"""
import collections
import gzip
import re
import sys

GROUPS = {
    "digi": [("particle writer, perigee propagation", r"VoidNavigator"), ("particle writer, rest", r"RootParticleWriter::writeT"),
             ("other ROOT writers", r"Root\w*Writer::writeT"), ("digitisation", r"DigitizationAlgorithm"),
             ("track finding and fits", r"Acts::Navigator|Track(Finding|Fitting)Algorithm|RefittingAlgorithm"),
             ("reading the Geant4 file", r"PodioReader"), ("Arrow tables", r"Arrow|parquet"),
             ("histograms and their fits", r"Minuit|TH1::Fit|libHist")],
    "pandora": [("Gaudi histograms", r"nlohmann|Histogram|GaudiCommonSvc"), ("cone clustering", r"ConeClusteringAlgorithm::Run"),
                ("other Pandora algorithms", r"lc_content::"), ("calorimeter digitisation", r"DDCaloDigi"),
                ("reading", r";Reader::|ROOTReader|getCollectionBuffers"), ("writing", r"Writer::")],
    "window": [("write", r"writeFrame"), ("read", r"readEntry|ROOTFrameData"), ("apply the window", r"(^|;)apply@"), ("free memory", r"~")],
}
CODE = {"digi": r"@(libActs|ActsPython|ActsExamples)", "pandora": r"@lib(LCContent|PandoraSDK|k4)", "window": r"@readout_window"}

stage, path = sys.argv[1:3]
rules = [(n, re.compile(p)) for n, p in GROUPS[stage]]
code, comm = re.compile(CODE[stage]), {"digi": "python3", "pandora": "python", "window": "readout"}[stage]
c, touched, total = collections.Counter(), collections.Counter(), 0
for line in gzip.open(path, "rt"):
    if line[0] == "#":
        continue
    n, phase, name, st = line.rstrip("\n").split("\t")
    if phase != "loop" or not name.startswith(comm):
        continue
    n = int(n)
    total += n
    g = next((k for k, rx in rules if rx.search(st)), "not attributed")
    c[g] += n
    touched[g] += n * bool(code.search(st.rsplit(";", 1)[-1]))
print("%s: %d samples" % (stage, total))
for k, v in c.most_common():
    print("%5.1f%%  %-40s rebuilt code %4.1f%%" % (100.0 * v / total, k, 100.0 * touched[k] / total))
print("rebuilt code in all: %.1f%%" % (100.0 * sum(touched.values()) / total))
