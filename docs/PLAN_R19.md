# Plan R19: a visit to LRU and back, and a slow server

Written on 2026-12-30, after R16 to R18 and the design runs below, before any measured run. Not committed at the time; the SHA-256 of this file, the
runner and the patches is stored in `results/r19/metadata_*.json`. Each part runs once and is reported whatever it shows.

## Why

R16 compared the layer with the upstream proposal (Redis pull request 15479) for one switch, with nearly every key read within a minute. It said
that it did not test two properties of the format tag: that a server can go to LRU and back, and that conversion has no time limit
(the proposal stops converting 60 s after the switch).

## Design runs (seeds 101 to 103, used before; not a result; `results/r19_design`)

- Visit of 3, 6 or 12 windows, one seed: over the visit and the 12 windows after it, the proposal was level with the unmodified server and the
  layer 0.6 to 0.9 points better than both.
- Slow server, 500 and 1,000 requests/s: the layer was 0.2 to 0.5 points WORSE than the proposal at 500/s with the default decay of one minute, 0.2 worse at
  1,000/s, and 0.3 better at 500/s with a decay time of ten minutes. Both were 2 or more points better than the unmodified server at 500/s.
- A variant of the layer that stamps a key with the time of its conversion instead of the switch (`r19-redis-translation-v7.diff`) was 0.1 points better
  than the layer on average of three seeds at 500/s and still behind the proposal. It is not adopted and not tested further.

## Runs (Redis 8.0.6; static LFU, unmodified, proposal, layer with K = 5, i.e. builds and settings of R16)

- R19a, visit, synthetic: workload and server settings of R16a; LFU for 20 windows of 10 s, LRU for 6, LFU for 12; seeds 5001 to 5010; 40 runs, 8 in parallel.
- R19b, slow server: the same workload at 500 requests/s, LRU for 60 windows of 10 s, then LFU for 60; decay time 1 (the default); seeds 5001 to 5010;
  40 runs, 13 in parallel, beside R20 (light load).
- R19c, visit, production traces: the 39 traces, cells, rate and windows (20,000 requests) of R16b and R17; LFU, then LRU for the 5 windows from the middle window on,
  then LFU; two repetitions; 624 runs, 5 in parallel. No design run was made for this part.

## Analysis

- Outcome: mean miss ratio from the first switch on: 18 windows (a), 60 windows (b), 10 windows (c). a and b paired by seed; c averaged over
  repetitions and then the two sizes, trace as the unit. 95% t intervals.
- Primary, Holm over the three: layer minus proposal in a, b and c.
- Secondary: layer and proposal minus unmodified; each minus static LFU; in a and c the visit and the time after the return alone; c by cache size.
- Pacing rule as before; invalid runs are repeated once. Runs start only on mains power.

## Deviations
