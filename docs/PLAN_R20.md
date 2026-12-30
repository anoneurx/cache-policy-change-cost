# Plan R20: the selector of R8a once more, unchanged, on 50 further unseen traces

Written on 2026-12-30, after R1 to R18 and before any trace named by the rule below was downloaded. Not committed at the time;
the SHA-256 of this file, the runner and the patch is stored in `experiments/redis/traces/r20/plan_sha256.json` before the download. Runs once and is
reported whatever it shows, beside R7a and R8a.

## Why

R7a (90 traces, price 0.10) missed the margin of 0.25 points to the better static policy; R8a (50 traces, price 0.05) met it. The controller had
changed in between, so the claim about the margin rests on one test. R20 repeats R8a without changing the controller.

## Runs

- Traces: the lists, order and selection rule of R7a and R8a, continued: the next 25 Tencent and the next 25 Alibaba volumes that pass. Every
  volume that R7a or R8a examined, selected or not, is excluded by name.
- Cache for 10% and 30% of the distinct keys, memory limit fitted as before, 20,000 requests/s, windows of 20,000 requests, seeds 1 and 2, five runs in parallel.
- Conditions: static LRU, static LFU (unmodified Redis 8.0.6), and the ledger controller of R8a with price 0.05, from LFU. 600 runs.
- One difference from R8a: the server under the controller is the final version of the layer (`patched6`, lazy, K = 5), which no longer converts
  on LFU to LRU. The build of R8a used K = 5 as well. The controller's code and parameters are unchanged.

## Analysis

- Outcome as in R7a and R8a: miss ratio from window 5 to the end; per cell the mean of the seeds; per trace the mean of the two sizes; trace is the unit.
- Primary 1 and 2, two-sided t tests, Holm over the two: controller minus static LFU, controller minus static LRU.
- Primary 3: the distance to the better static policy of each cell; the margin is met if the upper end of the 95% t interval is below 0.25 points.
- Secondary: worst cell; share of each static policy's distance that is closed; results per source; R8a and R20 together (100 traces).
- Pacing rule as before; invalid runs are repeated once.

## Deviations
