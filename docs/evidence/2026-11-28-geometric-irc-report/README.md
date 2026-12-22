# geomeTRIC IRC crash through a custom engine (draft report)

This report was posted on 2026-12-22 as leeping/geomeTRIC#256 (https://github.com/leeping/geomeTRIC/issues/256), shortened and with a link to #224, where a maintainer gives passing a `coords` file as the way round it.

- `repro.py`: the minimal reproduction, run in the engine image on 2026-12-21.
- `repro-output.txt`: its output, ending with the `AttributeError` at `geometric/optimize.py` line 1291.
- `draft-issue.md`: the longer first draft of that issue.

The workbench keeps the topology step (`runner/irc.py`, `topology_built`) until the engine test `test_the_irc_fails_without_the_topology_step_at_geometric_1_1_1` fails at a newer geomeTRIC, which shows that the fix has arrived.
