# Seven-tool baseline before zaif PR #12

Archived `summary.json` and `detail.csv` from the original `seven-tools` run
(126/126 pass, 577 metered requests). At that time zaif predated [PR #12](https://github.com/chy3xyz/zaif/pull/12)
(T0 input 989, 4,408 tokens / passed task, effective cost α=0.1 of 37,415, cache hit 62.5%).

The current published baseline in [`../baseline/`](../baseline/) is the `seven-tools-v2` run
with zaif `98cdf65` (PR #12 merged). See [`../zaif-cost-ab.md`](../zaif-cost-ab.md) for the
crossed pre/post A/B that isolates PR #12 from model path variance.
