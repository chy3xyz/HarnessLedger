# Per-task fixture overlays

`runner/bench.py` copies `fixtures/repo` first, then overlays `fixtures/tasks/<TASK>/`
on top of the working copy before `git init`. This lets larger multi-file packages
(`shopkit`) be added for T6–T8 without changing the snapshot or baseline tests of
T0–T5.
