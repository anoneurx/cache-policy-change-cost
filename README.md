# What changing the cache policy of a running system costs

Code, plans, raw results and manuscript for *What changing the cache policy of a running system costs: latency spikes and
out-of-memory kills in Linux, stale metadata in Redis and Valkey*.
Archived at https://doi.org/10.5281/zenodo.25613447 (always the latest version).
Version 2, with R16 to R20: https://doi.org/10.5281/zenodo.25801715, made from commit `c8f482b8`.

The study continued after that manuscript: R16 to R20 (30 December 2026) develop and test a handover layer for Redis and Valkey, compare it with
the fix proposed in Redis pull request 15479, and test a policy selector on top of it.

## Layout

- `paper/`: source and PDF of the earlier manuscript (to R15) and its supplement. The current manuscript, which uses R16 to R20, is not here yet. `make_figs.py` draws Figure 3 from `results/`.
- `docs/`: the plan of every experiment, unedited, with deviations, and the checksums of sources and traces.
- `experiments/kernel/`: the MGLRU toggle (K2, K3, R5e to R5g, R11, R15). `experiments/redis/`: Redis and Valkey.
- `results/`: raw results and summaries, with versions and seeds.
- `tests/`: tests of the patches and of the selector.

| Result in the paper | Data |
|---|---|
| Duration of the toggle | `results/k2`, `k2_fix`, `k2_618`, `k2_618_small` |
| Request latency | `results/r5f` |
| Both on a physical machine | `results/r15` |
| Out-of-memory kills | `results/r5g`, `r5g_618` |
| Static and switched designs | `results/k3`, `k3_fix`, `r5e` |
| One switch, Redis and Valkey | `results/r5a`, `r5b`, `r5c`, `r6e`, `r7b_*` |
| Production traces | `results/r10`, `r10_r13.json` |
| Throughput during the switch | `results/r9` |

## R16 to R20

| Experiment | Plan | Data |
|---|---|---|
| R16: layer against the upstream proposal, synthetic and 39 traces | `docs/PLAN_R16.md` | `results/r16` |
| R17: the 39 traces, three repetitions, Redis and Valkey | `docs/PLAN_R17.md` | `results/r17` |
| R18: folio sizes and toggle time (exploratory, no plan) | none | `results/r18` |
| R19: a visit to LRU and back; a slow server | `docs/PLAN_R19.md` | `results/r19`, design runs `r19_design` |
| R20: the selector of R8a on 49 further unseen traces | `docs/PLAN_R20.md` | `results/r20`, earlier test `r8_fresh` |

Main results, in percentage points of miss ratio (95% intervals and all comparisons are in the JSON summaries):

- After LRU to LFU on 39 traces the layer (K = 5) removed 44% of the extra misses in Redis and 47% in Valkey; the upstream proposal did equally well.
  With K = 15 it gained nothing on the traces.
- After LFU to LRU the proposal added 1.6 points on the synthetic workload; on a visit to LRU and back the layer missed 0.54 points less on the traces.
- On a very slow server (500 requests per second) the layer was 0.36 points behind the proposal.
- The selector beat always-LFU by 1.20 points and always-LRU by 0.66 on average, and just missed its planned margin (0.251 against 0.25).

The plans of R16, R17, R19 and R20 were recorded by SHA-256 before the runs, with the results or next to the trace lists, not by a public commit; they were published
after the runs. Logs of the individual servers are left out. Deviations: `results/r16/DEVIATIONS.md`, `results/r20/DEVIATIONS.md`.

## Conditions that the earlier manuscript does not report

Many Redis and Valkey runs also contain servers with an experimental patch that repairs the metadata after a switch
(conditions `eager`, `lazy`, `lazy15` and similar; `experiments/redis/patches/`, results `r2`, `r8b`, `r14`). It removed 63% to 81% of
the extra misses on the synthetic workload and, with K = 15 (R10), none on average on the 39 production traces.

The plans in `docs/` cover more experiments than the earlier manuscript uses; the tag `full-study` has all of them with their code and results.

## Reproduce

`python -m experiments.r9_analysis` and `python -m experiments.r10_analysis` recompute the summaries of R9, R10 and R11 from raw data,
and `python -m experiments.r15_analysis` that of R15. To repeat R15 elsewhere, move `results/r15` away and run
`sudo python3 experiments/kernel/laptop.py`.
`python -m experiments.redis.r16 analyse`, `r17 analyse`, `r19 analyse` and `r20 results/r20/r20/20261230T041618Z` do the same for R16, R17, R19 and R20.
`experiments/redis/build.sh` and `experiments/kernel/build/build_kernel.sh` build the servers and kernels; the folder must have no space in its path.
Traces are not redistributed; `experiments/redis/workloads/` downloads and selects them.

## Licence

Code: MIT (`LICENSE`). Results, documentation and manuscript: CC BY 4.0 (`LICENSE-CC-BY-4.0`). The Redis and Valkey patches stay under the
licences of those projects, and `experiments/kernel/build/mglru-switch-fix.patch` is kernel code under GPL-2.0.
