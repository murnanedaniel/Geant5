"""Ceiling of a cache of repeated table lookups within one e- or e+ step, from perf samples and the lookup counts of the census.
  python3 bench/telemetry/lookup_ceiling.py <stacks_ctx.tsv.gz> <census.txt.gz> [--node-ms 83.6]
The out-of-line lookups seen in the samples give a cost per call from above: their samples divided by the fewest calls they can be.
  inverse range   G4VMscModel::GetEnergy in G4UrbanMscModel::SampleScattering, called in every step with t > dtrl R, at least
                  (inverse_range_twice + inverse_range_three_times) of the steps
  mean free path  G4PhysicsVector::Value in G4UrbanMscModel::ComputeGeomPathLength, at least end_mean_free_path_twice of the steps
  stopping power  inlined everywhere; taken at the cost per call of the mean free path
Steps with the geometric path but a short energy loss would repeat the inverse range twice; the census counts none of them
(end_mean_free_path_twice equals inverse_range_three_times). The range at the start of the step is cached by Geant4 already.
The costs per call of the inlined copies are estimates from other call sites of the same lookups, not measured.
A cache removes one inverse range in inverse_range_twice, two in inverse_range_three_times, one mean free path in
end_mean_free_path_twice and one stopping power in dedx_twice (counts per step from G5_EM_CENSUS lookups).
Samples are turned into node-ms by their share of all samples times the node-ms per event of the official configuration."""
import argparse, collections, gzip

ap = argparse.ArgumentParser()
ap.add_argument("stacks"); ap.add_argument("census"); ap.add_argument("--node-ms", type=float, default=83.6)
a = ap.parse_args()
total, site = 0, collections.Counter()
for l in gzip.open(a.stacks, "rt"):
    if l.startswith("#"): continue
    n, part, region, stack = l.rstrip("\n").split("\t"); n = int(n); total += n
    if part not in ("e-", "e+"): continue   # all regions, as the census counts
    f = [x.split("@")[0] for x in stack.split(";")]
    s = " > ".join(f)
    if "G4UrbanMscModel::SampleScattering > G4VMscModel::GetEnergy" in s: site["inverse_range"] += n
    elif "G4UrbanMscModel::ComputeGeomPathLength > G4PhysicsVector::Value" in s: site["mean_free_path"] += n
L = collections.Counter()
for l in gzip.open(a.census, "rt"):
    if " lookups " in l:
        for kv in l.split()[2:]:
            k, v = kv.split("="); L[k] += int(v)
f = {k: L[k] / L["steps"] for k in L if k != "steps"}
inv_calls = f["inverse_range_twice"] + f["inverse_range_three_times"]      # fewest SampleScattering inverse ranges per step
mfp_calls = f["end_mean_free_path_twice"]
removed = {"inverse_range": site["inverse_range"] * (f["inverse_range_twice"] + 2 * f["inverse_range_three_times"]) / inv_calls,
           "mean_free_path": site["mean_free_path"],
           "stopping_power": site["mean_free_path"] * f["dedx_twice"] / mfp_calls}
to_ms = a.node_ms / total
print("samples %d; per step: %s" % (total, ", ".join("%s %.3f" % kv for kv in sorted(f.items()))))
for k, v in removed.items(): print("%-15s seen %6d samples, removable at most %8.0f samples = %.3f node-ms" % (k, site.get(k, 0), v, v * to_ms))
print("ceiling %.2f node-ms per event" % (sum(removed.values()) * to_ms))
