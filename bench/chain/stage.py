#!/usr/bin/env python3
"""Run one stage of the ColliderML v23 chain after Geant4 on one node and measure it.

    stage.py <stage> --runs-dir D --units 0-15 --concurrency K --result R.json [options]

Stages and what one unit is:
  digi      digitisation + ACTS tracking of one run (scripts/simulation/digi_and_reco.py), sim image
  pandora   Pandora particle flow of one run (scripts/simulation/pandora_reco.py), reco image 20261127
  tables    calorimeter, PFO and truth tables of one run (scripts/postprocessing/convert_reco_tables.py),
            reco image 20261106
  package   one chunk of the published parquet (scripts/postprocessing/package_native_parquet.py), sim image

Every unit is one container (podman-hpc), as in production. Units start as slots free up, at most K at once.
The node is sampled every second: busy CPU from /proc/stat, the sum of resident memory over all processes
of the user, and the node's used memory (MemTotal - MemAvailable, which includes memory-backed /tmp).

Timing (the ledger convention, docs/hill_climb.md):
  outer      first container start to last container exit, all units: the headline.
  in process the sum over units of the wall time of the stage's Python process inside its container,
             divided by K: what the node would take if containers started in no time and slots never idled.
CPU is user + system time of each unit's process tree inside its container (cpu_wrap.py), and also the
whole node's busy time from /proc/stat over the outer window. Host python is 3.6: keep this file 3.6-clean.
"""
import argparse
import datetime
import glob
import json
import os
import shlex
import socket
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))

IMAGES = {
    # ids from configs_production/v23_launch_spec.yaml (required_image_ids) of ColliderML-Production release/v23
    "sim": "localhost/colliderml/sw:pr-8-vtxlinks-20261121b",
    "pandora": "ghcr.io/opendatadetector/colliderml-reco:20261127",
    "tables": "localhost/colliderml/reco:20261106",
}
RECO_ENV = ("source /opt/key4hep-shim.sh && source /opt/pandora-stack/install/setup_stack.sh && "
            "source /opt/odd-install/bin/this_odd.sh && export K4ODD_PATH=/opt/k4ODD && "
            "export ODD_INSTALL_DIR=/opt/odd-install && "
            "export LD_LIBRARY_PATH=/opt/k4ODD/install/lib:/opt/k4ODD/install/lib64:$LD_LIBRARY_PATH")


def parse_units(s):
    out = []
    for part in s.split(","):
        if "-" in part:
            a, b = part.split("-")
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


def profiled(cmd, unit):
    """With G5_CPROFILE_DIR set, run the stage's Python script under cProfile, one profile per unit.
    With G5_PHASES_DIR set, run the tables stage under tables_phases.py, one record per unit."""
    d = os.environ.get("G5_PHASES_DIR")
    if d:
        return cmd.replace("python3 convert_reco_tables.py", "python3 %s/tables_phases.py %s/%s.json convert_reco_tables.py"
                           % (HERE, d, unit))
    d = os.environ.get("G5_CPROFILE_DIR")
    if not d:
        return cmd
    for script in ("convert_reco_tables.py", "package_native_parquet.py", "pandora_reco.py", "digi_and_reco.py"):
        cmd = cmd.replace("python3 %s" % script, "python3 -m cProfile -o %s/%s.prof %s" % (d, unit, script))
    return cmd


def inner_command(a, unit):
    """The command of one unit inside the image. `unit` is an int, or a shell word such as "$1"."""
    return profiled(_inner_command(a, unit), unit)


def _inner_command(a, unit):
    repo = a.cml_repo
    unit = str(unit)
    wrap = "python3 %s %s/units/%s.cpu.json" % (os.path.join(HERE, "cpu_wrap.py"), a.work, unit)
    seed = "ttbar_v23_run%s" % unit
    if a.stage == "digi":
        env = ("source %s >/dev/null 2>&1; [ -f /opt/acts-arrow/setup.sh ] && source /opt/acts-arrow/setup.sh; "
               "[ -f /opt/odd-install/bin/this_odd.sh ] && source /opt/odd-install/bin/this_odd.sh; " % a.cml_setup)
        cmd = ("cd %s/scripts/simulation && %s python3 digi_and_reco.py --config %s --output %s --output-subdir %s "
               "--seed %s" % (repo, wrap, a.config, a.runs_dir, unit, seed))
        return env + cmd
    if a.stage == "pandora":
        env = RECO_ENV + " && export PYTHONPATH=/opt/k4ODD/install/python:$PYTHONPATH && "
        cmd = ("cd %s/scripts/simulation && %s python3 pandora_reco.py --config %s --output %s --output-subdir %s "
               "--seed %s" % (repo, wrap, a.config, a.runs_dir, unit, seed))
        return env + cmd
    if a.stage == "tables":
        env = RECO_ENV + " && "
        cmd = ("cd %s/scripts/postprocessing && %s python3 convert_reco_tables.py --config %s --output %s "
               "--output-subdir %s --seed %s" % (repo, wrap, a.config, a.runs_dir, unit, seed))
        return env + cmd
    if a.stage == "package":
        env = "source %s >/dev/null 2>&1; " % a.cml_setup
        cmd = ("cd %s/scripts/postprocessing && %s python3 package_native_parquet.py --config %s --chunk-index %s"
               % (repo, wrap, a.config, unit))
        return env + cmd
    raise SystemExit("unknown stage " + a.stage)


class Monitor(threading.Thread):
    def __init__(self, period=1.0):
        threading.Thread.__init__(self)
        self.daemon = True
        self.period = period
        self.series = []
        self.stop = False
        self.uid = os.getuid()

    @staticmethod
    def cpu_jiffies():
        with open("/proc/stat") as f:
            v = [int(x) for x in f.readline().split()[1:]]
        # user nice system idle iowait irq softirq steal
        return sum(v[:3]) + sum(v[5:8]), v[4]

    @staticmethod
    def meminfo():
        m = {}
        with open("/proc/meminfo") as f:
            for line in f:
                k, v = line.split(":")
                m[k] = int(v.split()[0])
        return m

    def rss_kb(self):
        tot = 0
        for p in os.listdir("/proc"):
            if not p.isdigit():
                continue
            try:
                if os.stat("/proc/" + p).st_uid != self.uid:
                    continue
                with open("/proc/%s/statm" % p) as f:
                    tot += int(f.read().split()[1]) * 4
            except (OSError, ValueError, IndexError):
                pass
        return tot

    def sample(self):
        busy, iow = self.cpu_jiffies()
        m = self.meminfo()
        return [time.time(), busy, iow, self.rss_kb(), m["MemTotal"] - m["MemAvailable"], m.get("Shmem", 0)]

    def run(self):
        while not self.stop:
            self.series.append(self.sample())
            time.sleep(self.period)


START_ATTEMPTS = 3


def container_did_not_start(rc, marker):
    """podman-hpc ends with code 126 when a container cannot start, for example when its network helper fails
    ("pasta failed", seen when many containers start at once). The first thing a unit's command does inside the
    container is to create `marker`; if it is missing, nothing of the unit has run and the unit can start again.
    A command that ran and itself ended with 126 has made the marker, so it is not run again."""
    return rc == 126 and not os.path.exists(marker)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["digi", "pandora", "tables", "package"])
    ap.add_argument("--runs-dir", required=True, help="the runs directory (runs/<N>/ per run)")
    ap.add_argument("--config", required=True, help="stage config (bench/chain/make_configs.py)")
    ap.add_argument("--units", required=True, help="runs (or chunks for package), e.g. 0-15")
    ap.add_argument("--concurrency", type=int, required=True, help="units at once on the node")
    ap.add_argument("--events-per-unit", type=int, required=True)
    ap.add_argument("--events-total", type=int, help="events of all units when the last unit holds fewer (packaging: 65 of 1,000 and one of 536); used only if every unit ends well")
    ap.add_argument("--work", required=True, help="directory for logs and per-unit records")
    ap.add_argument("--result", required=True)
    ap.add_argument("--label", default="")
    ap.add_argument("--image", default=None, help="override the stage image")
    ap.add_argument("--cml-repo", default=os.environ.get("G5_CML_REPO"))
    ap.add_argument("--cml-setup", default=os.environ.get("G5_CML_SETUP"))
    ap.add_argument("--mounts", default=os.environ.get("G5_CML_MOUNTS", ""))
    ap.add_argument("--network", default="host",
                    help="podman network; the default user network failed to start ('pasta') in 2 of 112 containers")
    ap.add_argument("--podman-extra", default="", help="extra podman-hpc run arguments, e.g. '-v /tmp:/tmp'")
    ap.add_argument("--no-cache", action="store_true",
                    help="do not mount the cache directory (the harness of the first measurements, jobs 62883038 "
                         "and 62886018)")
    ap.add_argument("--one-container", action="store_true",
                    help="one container for the node: all units start inside it (at most K at once)")
    a = ap.parse_args()
    a.runs_dir = os.path.abspath(a.runs_dir)
    a.config = os.path.abspath(a.config)
    units = parse_units(a.units)
    image = a.image or IMAGES["sim" if a.stage in ("digi", "package") else a.stage]
    os.makedirs(os.path.join(a.work, "units"), exist_ok=True)
    mounts = []
    for m in [x for x in a.mounts.split(":") if x] + [HERE, a.work]:
        mounts += ["-v", "%s:%s" % (m, m)]
    # As production (scripts/cli/cli_utils.py build_podman_run_prefix): the config's cache directory is mounted and
    # named in COLLIDERML_CACHE. Without it the sim image's set-up script builds the ODD factory library and tries
    # to download the Geant4 data in every container.
    cache_dir = None
    if not a.no_cache:
        import yaml
        cache_dir = (yaml.safe_load(open(a.config)).get("common") or {}).get("cache_dir")
        if cache_dir:
            mounts += ["-v", "%s:%s" % (cache_dir, cache_dir), "-e", "COLLIDERML_CACHE=%s" % cache_dir]

    mon = Monitor()
    base = mon.sample()
    mon.start()
    t0 = time.time()
    pending = list(units)
    running = {}
    records = {}
    attempts = {}
    if a.one_container:
        # One container; inside it a small scheduler keeps at most K units running, each with its own log.
        lines = ["run_unit() { ( %s ) > %s/units/$1.log 2>&1; }" % (inner_command(a, "@U@").replace("@U@", "$1"), a.work)]
        lines.append("for u in %s; do while [ $(jobs -rp | wc -l) -ge %d ]; do sleep 0.5; done; run_unit $u & done; wait"
                     % (" ".join(str(u) for u in units), a.concurrency))
        script = os.path.join(a.work, "one_container.sh")
        open(script, "w").write("\n".join(lines) + "\n")
        log = open(os.path.join(a.work, "units", "container.log"), "w")
        cmd = (["podman-hpc", "run", "--rm", "--network", a.network] + mounts + a.podman_extra.split()
               + ["--entrypoint", "/bin/bash", image, script])
        for u in units:
            records[u] = {"unit": u, "container_start": t0}
        p = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT)
        rc = p.wait()
        log.close()
        for u in units:
            records[u]["container_end"] = time.time()
            records[u]["rc_container"] = rc
        pending = []
    while pending or running:
        while pending and len(running) < a.concurrency:
            u = pending.pop(0)
            attempts[u] = attempts.get(u, 0) + 1
            log = open(os.path.join(a.work, "units", "%d.log" % u), "w")
            marker = os.path.join(a.work, "units", "%d.started%d" % (u, attempts[u]))
            if os.path.exists(marker):
                os.remove(marker)  # left by an earlier invocation on the same work directory
            # Nothing of the unit runs if the marker cannot be made: the unit then ends with 1, not 126.
            cmd = (["podman-hpc", "run", "--rm", "--network", a.network] + mounts + a.podman_extra.split()
                   + ["--entrypoint", "/bin/bash", image, "-c", ': > %s || exit 1; %s' % (shlex.quote(marker), inner_command(a, u))])
            records[u] = {"unit": u, "container_start": time.time(), "container_attempts": attempts[u]}
            running[u] = (subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT), log, marker)
        time.sleep(0.5)
        for u in list(running):
            p, log, marker = running[u]
            if p.poll() is not None:
                log.close()
                del running[u]
                if container_did_not_start(p.returncode, marker) and attempts[u] < START_ATTEMPTS:
                    # The unit never ran: keep the log of the failed start and start it again.
                    os.replace(log.name, "%s.start%d" % (log.name, attempts[u]))
                    pending.insert(0, u)
                    continue
                records[u]["container_end"] = time.time()
                records[u]["rc_container"] = p.returncode
    t1 = time.time()
    mon.stop = True
    mon.join(5)
    end = mon.sample()

    for u in units:
        try:
            records[u].update(json.load(open(os.path.join(a.work, "units", "%d.cpu.json" % u))))
        except (OSError, ValueError):
            records[u]["rc"] = None
    ok = [records[u] for u in units if records[u].get("rc") == 0 and records[u].get("rc_container") == 0]
    n_ev = a.events_total if a.events_total and len(ok) == len(units) else a.events_per_unit * len(ok)
    wall = t1 - t0
    hz = os.sysconf("SC_CLK_TCK")
    s = mon.series
    res = {
        "schema": "geant5-chain-stage/1", "stage": a.stage, "label": a.label,
        "date_utc": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "slurm_job_id": os.environ.get("SLURM_JOB_ID"), "host": socket.gethostname(),
        "git_commit": os.environ.get("G5_GIT_COMMIT"), "image": image, "cml_repo": a.cml_repo,
        "cml_commit": subprocess.check_output(["git", "-C", a.cml_repo, "rev-parse", "HEAD"]).decode().strip(),
        "config": a.config, "runs_dir": a.runs_dir, "podman_extra": a.podman_extra, "cache_dir": cache_dir,
        "one_container": a.one_container,
        "units": len(units), "units_ok": len(ok), "concurrency": a.concurrency,
        "events_per_unit": a.events_per_unit, "events_total": n_ev,
        "wall_s_first_start_to_last_exit": round(wall, 2),
    }
    if ok:
        cpu = sum(r["user_s"] + r["sys_s"] for r in ok)
        inproc = sum(r["wall_s"] for r in ok) / a.concurrency
        node_busy = (end[1] - base[1]) / float(hz)
        node_iow = (end[2] - base[2]) / float(hz)
        res.update({
            "events_per_node_hour_outer": round(3600.0 * n_ev / wall, 1),
            "node_ms_per_event_outer": round(1000.0 * wall / n_ev, 3),
            "events_per_node_hour_in_process": round(3600.0 * n_ev / inproc, 1),
            "node_ms_per_event_in_process": round(1000.0 * inproc / n_ev, 3),
            "cpu_s_per_event": round(cpu / n_ev, 4),
            "cpu_node_ms_per_event": round(1000.0 * cpu / n_ev / 128, 3),
            "node_busy_cpu_s_per_event": round(node_busy / n_ev, 4),
            "node_busy_cpu_node_ms_per_event": round(1000.0 * node_busy / n_ev / 128, 3),
            "node_busy_core_fraction": round(node_busy / wall / 256, 4),   # of 256 hardware threads
            "node_busy_fraction_of_128_cores": round(node_busy / wall / 128, 4),
            "node_iowait_s_per_event": round(node_iow / n_ev, 4),
            "process_wall_s_mean": round(sum(r["wall_s"] for r in ok) / len(ok), 1),
            "process_wall_s_max": round(max(r["wall_s"] for r in ok), 1),
            "container_overhead_s_mean": round(sum(r["container_end"] - r["container_start"] - r["wall_s"]
                                                   for r in ok) / len(ok), 1),
            "peak_rss_gib_per_unit_max": round(max(r["maxrss_kb"] for r in ok) / 2 ** 20, 2),
        })
    if s:
        res["peak_rss_gib_per_node"] = round((max(x[3] for x in s) - base[3]) / 2 ** 20, 2)
        res["peak_node_used_gib"] = round((max(x[4] for x in s) - base[4]) / 2 ** 20, 2)
        res["peak_shmem_gib"] = round((max(x[5] for x in s) - base[5]) / 2 ** 20, 2)
    res["per_unit"] = [records[u] for u in units]
    res["series_columns"] = ["t", "busy_jiffies", "iowait_jiffies", "user_rss_kb", "node_used_kb", "shmem_kb"]
    res["series"] = s[::5]
    res["series_base"] = base
    json.dump(res, open(a.result, "w"), indent=1)
    print(json.dumps({k: v for k, v in res.items() if k not in ("per_unit", "series", "series_base")}))
    return 0 if len(ok) == len(units) else 1


if __name__ == "__main__":
    sys.exit(main())
