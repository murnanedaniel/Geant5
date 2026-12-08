#!/usr/bin/env python3
"""Tables of the free-calorimeter kill test (issue 1) from the result files.

  python3 bench/free_calo_report.py --costmap costmap_killcalo.json --stock-costmap costmap.json \
      --plugins plugin_costmap/prof*.json --out free_calo_tables.json

Prints markdown: what is left by subdetector and particle (per event, against stock), the
tracks stopped at each calorimeter envelope, and the tracks that entered the muon system."""
import argparse, collections, json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import costmap as cm

ap = argparse.ArgumentParser()
ap.add_argument("--costmap", required=True)
ap.add_argument("--stock-costmap", required=True)
ap.add_argument("--plugins", nargs="+", required=True, help="plugin JSON files of the profiled killed run")
ap.add_argument("--out", required=True)
a = ap.parse_args()

kc = json.load(open(a.costmap))["costmap"]
sc = json.load(open(a.stock_costmap))["costmap"]
ne_k, ne_s = kc["totals"]["events"], sc["totals"]["events"]
# Profiled CPU per event (stepping time) for absolute ms per event per row.
out = {"events_killed": ne_k, "events_stock": ne_s}


def per_event_rows(key, field):
    s = {r[field]: r for r in sc[key]}
    rows = []
    for r in kc[key]:
        st = s.get(r[field], {})
        rows.append({field: r[field], "time_share": r["time_share"], "ms_per_event": 1e3 * r["seconds"] / ne_k,
                     "steps_per_event": r["steps"] / ne_k,
                     "stock_ms_per_event": 1e3 * st.get("seconds", 0) / ne_s,
                     "stock_steps_per_event": st.get("steps", 0) / ne_s, "ns_per_step": r["ns_per_step"]})
    return rows


out["by_subdetector"] = per_event_rows("by_subdetector", "subdetector")
out["by_particle"] = per_event_rows("by_particle", "particle")
out["by_process"] = per_event_rows("by_process", "process")

kills, muon = collections.Counter(), collections.Counter()
kill_e, muon_e = collections.Counter(), collections.Counter()
n_ev = 0
for f in a.plugins:
    d = json.load(open(f))
    n_ev += d["n_events"]
    kv, pa = d["kill_volumes"], d["particles"]
    for v, p, n, e in d["killed_tracks"]:
        k = (cm.subdetector(kv[v] + "|"), cm.particle_group(pa[p]))
        kills[k] += n; kill_e[k] += e
    for v, p, n, e in d["muon_entries"]:
        k = (cm.subdetector(kv[v] + "|"), cm.particle_group(pa[p]))
        muon[k] += n; muon_e[k] += e
out["plugin_events"] = n_ev
out["killed"] = [{"volume": k[0], "particle": k[1], "tracks_per_event": n / n_ev,
                  "ekin_gev_per_event": kill_e[k] / n_ev / 1e3} for k, n in kills.most_common()]
out["muon_entries"] = [{"volume": k[0], "particle": k[1], "tracks_per_event": n / n_ev,
                        "ekin_gev_per_event": muon_e[k] / n_ev / 1e3} for k, n in muon.most_common()]
json.dump(out, open(a.out, "w"), indent=1)

tot_k = 1e3 * kc["totals"]["step_seconds"] / ne_k
tot_s = 1e3 * sc["totals"]["step_seconds"] / ne_s
print(f"stepping CPU per event: killed {tot_k:.0f} ms, stock {tot_s:.0f} ms; steps per event "
      f"{kc['totals']['steps_per_event']:.0f} against {sc['totals']['steps_per_event']:.0f}\n")
for key, field, name in (("by_subdetector", "subdetector", "Subdetector"), ("by_particle", "particle", "Particle"),
                         ("by_process", "process", "Process")):
    print(f"| {name} | Share of stepping time | CPU ms per event | Stock CPU ms per event | Steps per event | Stock steps per event | ns per step |")
    print("|---|---|---|---|---|---|---|")
    for r in out[key][:10]:
        print(f"| {r[field]} | {100*r['time_share']:.1f}% | {r['ms_per_event']:.0f} | {r['stock_ms_per_event']:.0f} | "
              f"{r['steps_per_event']:,.0f} | {r['stock_steps_per_event']:,.0f} | {r['ns_per_step']:,.0f} |")
    print()
for key, name in (("killed", "Stopped at"), ("muon_entries", "Entered")):
    tot = sum(r["tracks_per_event"] for r in out[key]); te = sum(r["ekin_gev_per_event"] for r in out[key])
    print(f"{key}: {tot:,.0f} tracks and {te:,.1f} GeV of kinetic energy per event\n")
    print(f"| {name} | Particle | Tracks per event | Kinetic energy per event (GeV) |\n|---|---|---|---|")
    for r in out[key][:14]:
        print(f"| {r['volume']} | {r['particle']} | {r['tracks_per_event']:,.1f} | {r['ekin_gev_per_event']:,.2f} |")
    print()
