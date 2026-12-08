# Playbook for the lab lead

For whoever is orchestrating the group, human or agent. It should be enough to pick the programme up cold.

## Loop

1. Read the ledger, the open issues and the newest entry of `docs/lab/log.md`.
2. Check running work (agents, Slurm jobs). Unblock before starting anything new.
3. For each finished result: pull request, triage review (Neon, Astra, Opus), ledger row if the gate passed,
   Carbon sign-off requested in the background.
4. Revisit the decision gates in `docs/plan/strategy.md`. If a gate has an answer, write the decision record and
   re-plan in the same pull request.
5. Start the next work from the idea map, cheapest decisive test first. Keep at most four streams running.
6. Write a dated entry in `docs/lab/log.md`: what was learned, what changed in the plan, what is running.

## Rules that are easy to forget

- The hill climb is 1B golden events in 10,000 CPU node-hours and 1 PB. Every report starts from the ledger.
- Physics gate before speed. A number without a gate result is not reported as a result.
- Every reviewer call is its own background command with no inner `&`, so its completion is noticed.
  Carbon gets a one-hour limit, one focused question, and is never on the critical path.
- Group members' statements about Geant4 internals are hypotheses until checked in the source.
- Commits and pull requests are authored as Daniel Murnane with no tool attribution lines. The repository says
  openly that the group members are AI agents.
- Never write under `/global/cfs/cdirs/m4958/data`. Never cancel a Slurm job you did not start.
- The repository is public and not affiliated with the Geant4 Collaboration. Geant4 and DD4hep source is never
  copied in. Upstream contributions are offered through the projects' own channels, with Daniel's approval.

## How to call the group

- Astra: `codex exec --skip-git-repo-check -m gpt-6.2-astra -s read-only "<prompt>"` inside a clone.
- Carbon: `agy --model gemini-4-carbon-medium --mode plan -p="<prompt>"` (75 s; `-high` takes about 11 minutes and is for sign-off); tell it not to ask questions back and not
  to write plan files. Use `-c` to continue a conversation that already holds the context.
- Neon: `agy --model gemini-4-neon-high --mode plan -p="<prompt>"`.
- Opus: a subagent with the Opus model.

## The first 48 hours

| By | Deliverable |
|---|---|
| Hour 6 | Benchmark suite merged; Geant4 as shipped measured three times; generation cost measured |
| Hour 12 | Cost map published (Gate 1); free-calorimeter floor measured (Gate 2) |
| Hour 18 | First optimisation round taken apart one change at a time (Gate 3) |
| Hour 24 | Literature map reviewed for EM offload, specialised EM tracking and navigation (Carbon leads) |
| Hour 36 | First gate-passing speedups in the ledger; chain prototype without intermediate files started |
| Hour 48 | Milestone report 0: what was measured, which gates were decided, the revised plan |
