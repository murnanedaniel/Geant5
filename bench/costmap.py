#!/usr/bin/env python3
"""Turn the JSON files of the benchmark plugin into a cost map.

  python3 bench/costmap.py plugin1.json [plugin2.json ...] --out costmap.json

The cost map has steps and time by subdetector, by material, by particle type, by physics
process and by kinetic energy, the largest joint cells, tracks by creator process, and one
row per event. Times are CPU seconds summed over events; shares are of the time seen by the
stepping action. Time outside stepping is reported once, in the totals.
"""
import argparse
import collections
import json
import re
import sys

_TRAIL = re.compile(r"(_endcap)?_\d+(#\d+)?$")
_SIDE = re.compile(r"EndCap[PN]$")


def subdetector(region):
    """'AV_3134!ECal_3#3!ECalEndcap_endcap_1#1|Silicon|sensitive' -> 'ECalEndcap'."""
    top = region.split("|")[0].split("!")[-1]
    top = _TRAIL.sub("", top)
    top = _SIDE.sub("EndCap", top)
    return {"world_volume": "World"}.get(top, top)


def particle_group(name):
    if name in ("e-", "e+", "gamma", "neutron", "proton", "ion"):
        return name
    if name in ("pi+", "pi-"):
        return "pi+-"
    if name in ("mu+", "mu-"):
        return "mu+-"
    if name in ("kaon+", "kaon-", "kaon0L", "kaon0S"):
        return "kaon"
    if name in ("deuteron", "triton", "He3", "alpha"):
        return "light ion"
    if name.startswith("nu_") or name.startswith("anti_nu_"):
        return "neutrino"
    return "other"


def process_group(name):
    if name in ("Transportation", "CoupledTransportation"):
        return "Transportation"
    if name.endswith("Inelastic") or name in ("photonNuclear", "electronNuclear", "positronNuclear", "muonNuclear"):
        return "hadInelastic"
    if "CaptureAtRest" in name:
        return "captureAtRest"
    if name in ("hIoni", "ionIoni", "muIoni"):
        return "hIoni/ionIoni/muIoni"
    return name


class Acc:
    def __init__(self):
        self.steps = 0
        self.seconds = 0.0
        self.length_mm = 0.0
        self.edep_mev = 0.0

    def add(self, steps, seconds, length, edep):
        self.steps += steps
        self.seconds += seconds
        self.length_mm += length
        self.edep_mev += edep


def _table(accs, total_steps, total_seconds, key_names, limit=None):
    rows = []
    for key, a in accs.items():
        row = dict(zip(key_names, key if isinstance(key, tuple) else (key,)))
        row.update({
            "steps": a.steps,
            "seconds": round(a.seconds, 4),
            "time_share": round(a.seconds / total_seconds, 5) if total_seconds else 0.0,
            "step_share": round(a.steps / total_steps, 5) if total_steps else 0.0,
            "ns_per_step": round(1e9 * a.seconds / a.steps, 1) if a.steps else 0.0,
            "mean_step_mm": round(a.length_mm / a.steps, 4) if a.steps else 0.0,
            "edep_gev": round(a.edep_mev / 1e3, 4),
        })
        rows.append(row)
    rows.sort(key=lambda r: -r["seconds"])
    return rows[:limit] if limit else rows


def event_table(paths):
    rows = []
    for p in paths:
        with open(p) as f:
            d = json.load(f)
        tps = d["ticks_per_second"] or 1.0
        for e in d["events"]:
            rows.append({"event": e["event"], "primaries": e["primaries"], "tracks": e["tracks"], "steps": e["steps"],
                         "cpu_s": e["cpu_s"], "cycle_cpu_s": e["cycle_cpu_s"], "step_s": round(e["step_ticks"] / tps, 4),
                         "edep_gev": round(e["edep_mev"] / 1e3, 3), "rss_mb": round(e["rss_kb"] / 1024.0, 1)})
    rows.sort(key=lambda r: r["event"])
    return rows


def aggregate(paths):
    dims = {k: collections.defaultdict(Acc) for k in (
        "subdetector", "subdetector_material", "particle", "particle_group", "process", "process_group",
        "energy", "subdetector_particle", "particle_energy", "particle_process", "joint")}
    tracks_by = collections.defaultdict(lambda: [0, 0.0])
    tracks_particle = collections.defaultdict(lambda: [0, 0.0])
    tracks_creator = collections.defaultdict(lambda: [0, 0.0])
    n_events = 0
    tot_steps = 0
    tot_step_s = 0.0
    tot_cpu = tot_cycle = 0.0
    tot_tracks = 0
    for p in paths:
        with open(p) as f:
            d = json.load(f)
        tps = d["ticks_per_second"] or 1.0
        regions, particles, processes, ebins = d["regions"], d["particles"], d["processes"], d["energy_bins"]
        n_events += d["n_events"]
        for e in d["events"]:
            tot_cpu += e["cpu_s"]
            tot_cycle += e["cycle_cpu_s"]
            tot_tracks += e["tracks"]
        for r, pa, pr, eb, steps, ticks, length, edep in d["step_cells"]:
            sec = ticks / tps
            reg = regions[r]
            sub = subdetector(reg)
            _, mat, sens = reg.split("|")
            part = particles[pa]
            proc = processes[pr]
            pg = particle_group(part)
            prg = process_group(proc)
            for key, k in (("subdetector", sub), ("subdetector_material", (sub, mat, sens)), ("particle", part),
                           ("particle_group", pg), ("process", proc), ("process_group", prg), ("energy", ebins[eb]),
                           ("subdetector_particle", (sub, pg)), ("particle_energy", (pg, ebins[eb])),
                           ("particle_process", (pg, prg)), ("joint", (sub, pg, prg))):
                dims[key][k].add(steps, sec, length, edep)
            tot_steps += steps
            tot_step_s += sec
        for pa, pr, n, ekin in d["track_cells"]:
            part, proc = particles[pa], processes[pr]
            for acc, k in ((tracks_by, (particle_group(part), proc)), (tracks_particle, particle_group(part)),
                           (tracks_creator, proc)):
                acc[k][0] += n
                acc[k][1] += ekin

    def ttable(acc, names, limit=None):
        total = sum(v[0] for v in acc.values()) or 1
        rows = []
        for k, (n, ekin) in acc.items():
            row = dict(zip(names, k if isinstance(k, tuple) else (k,)))
            row.update({"tracks": n, "track_share": round(n / total, 5), "mean_ekin_mev": round(ekin / n, 4) if n else 0})
            rows.append(row)
        rows.sort(key=lambda r: -r["tracks"])
        return rows[:limit] if limit else rows

    ev = max(1, n_events)
    out = {
        "schema": "geant5-costmap/1",
        "sources": list(paths),
        "totals": {
            "events": n_events, "steps": tot_steps, "tracks": tot_tracks,
            "step_seconds": round(tot_step_s, 3),
            "event_cpu_s": round(tot_cpu, 3),
            "event_cycle_cpu_s": round(tot_cycle, 3),
            "steps_per_event": round(tot_steps / ev, 1), "tracks_per_event": round(tot_tracks / ev, 1),
            "step_seconds_per_event": round(tot_step_s / ev, 3),
            "event_cpu_s_per_event": round(tot_cpu / ev, 3),
            "cycle_cpu_s_per_event": round(tot_cycle / ev, 3),
            "share_outside_stepping_in_event": round(1.0 - tot_step_s / tot_cpu, 4) if tot_cpu else None,
            "share_between_events": round(1.0 - tot_cpu / tot_cycle, 4) if tot_cycle else None,
            "mean_ns_per_step": round(1e9 * tot_step_s / tot_steps, 1) if tot_steps else None,
        },
        "by_subdetector": _table(dims["subdetector"], tot_steps, tot_step_s, ("subdetector",)),
        "by_subdetector_material": _table(dims["subdetector_material"], tot_steps, tot_step_s,
                                          ("subdetector", "material", "sensitive")),
        "by_particle": _table(dims["particle_group"], tot_steps, tot_step_s, ("particle",)),
        "by_particle_name": _table(dims["particle"], tot_steps, tot_step_s, ("particle",), limit=40),
        "by_process": _table(dims["process_group"], tot_steps, tot_step_s, ("process",)),
        "by_process_name": _table(dims["process"], tot_steps, tot_step_s, ("process",), limit=60),
        "by_energy": _table(dims["energy"], tot_steps, tot_step_s, ("energy",)),
        "by_subdetector_particle": _table(dims["subdetector_particle"], tot_steps, tot_step_s,
                                          ("subdetector", "particle")),
        "by_particle_energy": _table(dims["particle_energy"], tot_steps, tot_step_s, ("particle", "energy")),
        "by_particle_process": _table(dims["particle_process"], tot_steps, tot_step_s, ("particle", "process")),
        "top_joint": _table(dims["joint"], tot_steps, tot_step_s, ("subdetector", "particle", "process"), limit=60),
        "tracks_by_particle": ttable(tracks_particle, ("particle",)),
        "tracks_by_creator": ttable(tracks_creator, ("creator_process",), limit=40),
        "tracks_by_particle_creator": ttable(tracks_by, ("particle", "creator_process"), limit=40),
        "events": event_table(paths),
    }
    return out


def print_summary(cm, n=8):
    t = cm["totals"]
    print("cost map: %d events, %.3g steps, %.3g tracks, %.2f CPU-s per event (%.1f%% outside stepping)"
          % (t["events"], t["steps"], t["tracks"], t["event_cpu_s_per_event"],
             100 * (t["share_outside_stepping_in_event"] or 0)))
    for title, key, cols in (("subdetector", "by_subdetector", ("subdetector",)),
                             ("particle", "by_particle", ("particle",)),
                             ("process", "by_process", ("process",)),
                             ("subdetector x particle x process", "top_joint", ("subdetector", "particle", "process"))):
        print("-- by %s" % title)
        for r in cm[key][:n]:
            print("  %-48s %6.2f%% time  %6.2f%% steps  %7.0f ns/step"
                  % (" / ".join(str(r[c]) for c in cols), 100 * r["time_share"], 100 * r["step_share"], r["ns_per_step"]))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plugin_json", nargs="+")
    ap.add_argument("--out")
    a = ap.parse_args()
    cm = aggregate(a.plugin_json)
    if a.out:
        with open(a.out, "w") as f:
            json.dump(cm, f, indent=1)
    print_summary(cm)


if __name__ == "__main__":
    sys.exit(main())
