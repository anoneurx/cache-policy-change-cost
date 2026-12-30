# Plan R16: the handover layer against the fix proposed upstream

Written on 2026-12-27, before any run below and after R1 to R15 were analysed. Not committed at the time of the runs; the SHA-256 of
this file, the runner and both patches is stored in `metadata.json` of each part. Each part runs once and is reported whatever it shows.

## Why

Redis pull request 15479 (open, by others) also converts the metadata after a policy change. It differs from our layer in three ways: it has no
format flag and guesses the format from the process uptime; it converts only within 60 s of the switch; and it gives every old key
the same value (counter 5 on LRU to LFU, "accessed now" on LFU to LRU). We compare the two, and separate the effect of the flag from that of the rank.

## Builds (Redis 8.0.6)

- `stock`; `prfix`: pull request at commit 421b5c8 backported (`r16-redis-pr15479-backport.diff`);
  `patched6`: our final version (v5) plus `lru-translate-rank no`, which gives every stale key the counter K instead of one that follows its recency rank.

## R16a: synthetic switch

The switch experiment of R5a (`r14.py` CFG), seeds 4001 to 4010 (never used), 8 runs in parallel.
- LRU to LFU: `static`, `stock`, `pr`, `const5` (flag, no rank, K=5), `lazy5` (flag and rank, K=5), `lazy15` (K=15).
- LFU to LRU: `static`, `stock`, `pr`, `lazy` (converts nothing).
- Outcome: mean miss ratio of the ten windows after the switch, paired by seed, 95% t intervals.
- Primary, Holm over the three: lazy5 - pr, lazy15 - pr (LRU to LFU), lazy - pr (LFU to LRU). Secondary: const5 - pr, lazy5 - const5, each - stock.

## R16b: production traces

R10's runner, traces (39), cache sizes (10%, 30%), switch and outcome. One run per cell of `static_lfu`, `stale`, `pr`, `lazy5`, `lazy15`; 390 runs, 5 in parallel.
Traces are downloaded again and must match the SHA-256 recorded in R5d and R6a.
- Primary, Holm over the three: lazy5 - pr, lazy15 - pr, pr - stale, per trace (mean of the two sizes), t intervals.
- Secondary: lazy5 - stale, lazy15 - stale, stale - static_lfu (a repeat of R10); the split by cache size.

Pacing rule as before: a run with more than 5% of its windows under 95% of the target rate is invalid and repeated once.

## Deviations

