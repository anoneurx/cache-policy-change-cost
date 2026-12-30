# R20: deviations

The plan file is left as it was at the start, so that its SHA-256 still matches `experiments/redis/traces/r20/plan_sha256.json`.

- 2026-12-30, before any analysis: the trace `tencent_23944` passed the selection rule but has only 117 distinct keys in 1,000,000 requests. Both cache sizes fell to
  the runner's floor of 100 keys, and the server refused writes (used memory above the limit, nothing left to evict) before the first window ended, in all three conditions.
  It gives no result for any condition and is left out: 49 traces, 588 runs. It is not replaced.
- The exception from that trace stopped the runner from recording later results: 232 runs were recorded, the rest ran but were not written. The unrecorded
  runs were executed again. The runner, the configuration and the controller are unchanged; the two cells were taken out of
  `cells.json` (the full list is kept as `cells_planned.json`). No result of an unrecorded run was seen.
