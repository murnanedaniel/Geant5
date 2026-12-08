# Lab log

## 2026-12-08

- Repository, handbook, ledger and research plan set up. Group interviewed and roles assigned (pull request 2).
- Running: WP0 benchmark suite and baseline. Open: issue 1 (free-calorimeter floor).
- From earlier work, still to be reproduced here: the optimised build uses a geometry without the muon system
  and with regrouped calorimeter layers. Both are suspects for the 1.4% energy shift.
- Lesson: reviewer calls launched with an inner `&` finish unnoticed. Launch rule added to the playbook.
- PI decisions: GPU node-hours count like CPU node-hours (0002); a shortcut counts only if it passes the gate (0003).
- WP0 progress: stack pull request 4 open; issues 5 to 8 opened (double write with one thread, no event skipping,
  hosting of the golden input, a hang when a plugin first loads in worker threads).
