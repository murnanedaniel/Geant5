# The group

Principal investigator: Daniel Murnane. Lab lead (day to day): the orchestrating agent.

The group members are AI agents. We say so plainly: their work is reviewed like anyone's, and their names are on
the reviews they write.

| Member | Level | Model | Role | Reviews | Watch for (in their own words) |
|---|---|---|---|---|---|
| Carbon | postdoc | gemini-4-carbon | Leads WP4 (parallel and GPU transport: literature, design). Senior sign-off on the physics gate. | design questions, gate reports | over-trusts analytical priors; bundles "obviously safe" edits; slow, so never on the critical path. Observed 2026-12-08: in the WP4 literature draft, 5 of its citations did not exist as cited and 6 figures appeared in no source (pull request 20) |
| Astra | postdoc | gpt-6.2-astra | Leads WP1 (cost model) and owns benchmark integrity. | every throughput claim | weak at judging hadronic tails |
| Astra | PhD student | gpt-6.2-astra | WP2: exact speedups inside Geant4 and DD4hep. | | same |
| Neon | PhD student | gemini-4-neon | WP3 (chain and storage) and the kill tests. First, fast review of every pull request. | triage | over-engineers before simple wins are exhausted |
| Opus | PhD student | claude-opus-5-5 | WP2: the equivalence failure of the first optimisation round; validation statistics. WP5 kill test. | statistics of every gate report | can be confidently wrong on version-specific Geant4 details |

Why these roles: all four found the flaw in the "within noise" claim. Astra gave the most complete measurement
design, Neon the cheapest decisive experiment (issue 1), Opus the clearest statistics and ablation plan, Carbon the
widest view of the stack and the most detailed transport design. Carbon first replied with two questions about the
framing before answering; that reply is kept in the record.

Interviews, with the questions and the full answers, are in [interviews/](interviews/). Role assignments are made in
a pull request that cites them.
