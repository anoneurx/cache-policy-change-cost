# Plan R17: the production-trace switch again, on mains power, repeated, and on Valkey

Written on 2026-12-29, after R16 was analysed and before any run below. Not committed at the time of the runs; the SHA-256 of this file, the
runner and the patches is stored in `results/r17/metadata.json`. The block runs once and is reported whatever it shows. R16 stays in the paper's data.

## Why

R16b had one run per trace, cache size and condition, part of it on battery power, and covered Redis only.

## Runs

- Traces (39), cache sizes (10%, 30%), switch, rate, windows and outcome of R10 and R16b. Five runs in parallel. Three repetitions (R16's single
  run is not one of them). The request order is the same in each repetition; Redis's sampling and the timing differ.
- Redis 8.0.6, builds of R16: `static_lfu`, `stale`, `pr`, `lazy5`, `lazy15`. 390 runs per repetition.
- Valkey 9.2.2: `static_lfu`, `stale` (unmodified), `lazy5` (`valkey-patched2`, the final version of R14; its counter limit is fixed at 5).
  234 runs per repetition. The memory limit is fitted on unmodified Valkey as R10 did on Redis. There is no upstream proposal for Valkey to compare with.
- Order: repetition by repetition; within one, cells in turn with the conditions in an order fixed by a checksum.
- Power: a run starts only on mains power, and a run that ends off mains is discarded and made again. The state is saved with each run.

## Analysis

- Outcome per run: mean miss ratio of the ten windows after the switch. Mean over repetitions, then over the two sizes; the trace is the unit (n = 39).
- Primary, two-sided t tests, Holm over the four: Redis lazy5 - pr, lazy15 - pr, pr - stale (as in R16); Valkey lazy5 - stale.
- Secondary: Redis lazy5 - stale, lazy15 - stale; stale - static_lfu on both; each repetition alone; the standard deviation between repetitions of a cell.
- If only one or two repetitions are complete at the time of writing, the complete ones are reported and their number is stated.

Pacing rule as before: a run with more than 5% of its windows under 95% of the target rate is invalid and repeated once.

# R18: folio sizes on the laptop's kernel (exploratory, not planned before it was seen)

`experiments/kernel/folio/run.py`: the laptop's kernel image in a guest with 6 GiB and 4 processors, a 4 GiB file on ext4, read with the default
read-ahead (128 KiB) or with read-ahead off, folios on the LRU lists counted by size from `/proc/kpageflags`, then ten toggles each way per cell. A first pass
with one fill and one toggle per cell (`results/r18/pass0`) gave the same picture; `results/r18/pass1` is the one reported.

## Deviations
