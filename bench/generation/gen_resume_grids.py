#!/usr/bin/env python3
"""Finish an interrupted grid run of an aMC@NLO process: run only the channels without a result.

    gen_resume_grids.py <process dir> [--nb-core N] [--name run_build] [--dry-run]

MadGraph 3.5.9 has no such mode: a fresh launch deletes every channel directory, and --only_generation needs
SubProcesses/job_status.pkl, written only when the second grid step has ended for all channels. Here the launch
of the process is used with three methods replaced: nothing is deleted, the seed in SubProcesses/randinit is
kept, and a channel with res_<step>.dat is not run again. An interrupted channel starts its step again from the
grids of the step before. The results are collected and the summary is written by MadGraph itself.
"""
import argparse
import glob
import importlib.machinery
import importlib.util
import os
import sys

ap = argparse.ArgumentParser()
ap.add_argument("process")
ap.add_argument("--nb-core", type=int, default=0)
ap.add_argument("--name", default="run_build")
ap.add_argument("--dry-run", action="store_true")
a = ap.parse_args()
me = os.path.realpath(a.process)


def has_result(d, step):
    f = os.path.join(d, "res_%d.dat" % step)
    return os.path.isfile(f) and len(open(f).read().split()) >= 7


if a.dry_run:
    for step in (0, 1):
        todo, n = [], 0
        for p in open(me + "/SubProcesses/subproc.mg").read().split():
            for c in open("%s/SubProcesses/%s/channels.txt" % (me, p)).readline().split():
                n += 1
                d = "%s/SubProcesses/%s/GF%s" % (me, p, c)
                if not has_result(d, step):
                    todo.append("%s/GF%s" % (p, c))
        print("step %d: %d channels, %d to run: %s" % (step, n, len(todo), " ".join(todo[:10])))
    sys.exit(0)

loader = importlib.machinery.SourceFileLoader("me_generate_events", me + "/bin/generate_events")
spec = importlib.util.spec_from_loader(loader.name, loader)
ge = importlib.util.module_from_spec(spec)
sys.argv = [me + "/bin/generate_events"]
loader.exec_module(ge)
Cmd = ge.run.aMCatNLOCmd
run_all = Cmd.run_all_jobs


def run_missing(self, jobs, step, fixed_order=True):
    todo = [j for j in jobs if step > 1 or not has_result(j["dirname"], step)]
    print("RESUME step %d: %d of %d channels to run" % (step, len(todo), len(jobs)), flush=True)
    if todo:
        run_all(self, todo, step, fixed_order=fixed_order)


Cmd.clean_previous_results = lambda self, *args, **kw: None
Cmd.update_random_seed = lambda self: None
Cmd.run_all_jobs = run_missing
ge.set_configuration()
cmd = ge.run.aMCatNLOCmd(me_dir=me)
line = "launch -x -f --name %s" % a.name
if a.nb_core:
    cmd.exec_cmd("set nb_core %d --no_save" % a.nb_core, postcmd=False)
    cmd.exec_cmd("set run_mode 2 --no_save", postcmd=False)
cmd.run_cmd(line)
cmd.run_cmd("quit")
