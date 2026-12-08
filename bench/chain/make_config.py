#!/usr/bin/env python3
"""Write one stage config for bench/chain/stage.py from the v23 production config of ColliderML-Production.

    make_config.py <stage> --cml-repo R --runs-dir D --events-per-run N --out cfg.yaml [--set key=value ...]

Source: configs_production/hard_scatter/ttbar/v23/<stage>_config.yaml at the checked-out commit (8e27d4c, the
code of the v23 PU0 extension rehearsal, job 62767125). What is changed, and nothing else:
  - the provenance block is removed (read by run_stage.py only, which is not used here);
  - output paths point to the runs directory of the measurement;
  - digitisation: events = events per run (1,024 here; production runs have 1,280);
  - packaging: run_size = events per run, release_events = runs x events per run; chunk_size stays 1,000;
  - --set key=value (dotted keys, YAML values) for the packing variants, recorded in the result.
"""
import argparse
import os

import yaml

FILES = {"digi": "digitization", "pandora": "pandora_reco", "tables": "reco_tables", "package": "package_parquet"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=sorted(FILES))
    ap.add_argument("--cml-repo", default=os.environ.get("G5_CML_REPO"))
    ap.add_argument("--runs-dir", required=True)
    ap.add_argument("--events-per-run", type=int, required=True)
    ap.add_argument("--runs", type=int, default=16)
    ap.add_argument("--out", required=True)
    ap.add_argument("--set", action="append", default=[])
    a = ap.parse_args()
    src = os.path.join(a.cml_repo, "configs_production/hard_scatter/ttbar/v23/%s_config.yaml" % FILES[a.stage])
    c = yaml.safe_load(open(src))
    c.pop("provenance", None)
    base = os.path.dirname(os.path.abspath(a.runs_dir))
    c.setdefault("common", {})["output_base_dir"] = base
    if a.stage == "digi":
        c["events"] = a.events_per_run
    if a.stage == "package":
        c["runs_dir"] = os.path.abspath(a.runs_dir)
        c["parquet_dir"] = os.path.join(base, "parquet")
        c["input_base_dir"] = c["output_base_dir"] = base
        c["run_size"] = a.events_per_run
        c["release_events"] = a.events_per_run * a.runs
    for kv in a.set:
        k, v = kv.split("=", 1)
        d = c
        parts = k.split(".")
        for p in parts[:-1]:
            d = d.setdefault(p, {})
        d[parts[-1]] = yaml.safe_load(v)
    c["_geant5"] = {"source": src, "set": a.set}
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    yaml.safe_dump(c, open(a.out, "w"), sort_keys=False)
    print(a.out)


if __name__ == "__main__":
    main()
