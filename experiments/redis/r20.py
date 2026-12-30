"""Planned analysis of R20 (docs/PLAN_R20.md): python -m experiments.redis.r20 RUN_DIR [REPEAT_DIR] -> results/r20/r20.json"""
import json
import sys
from pathlib import Path

import numpy as np

from ..common import metadata
from .r16 import holm, lines, ti

C, F, R = "ledger5_from_lfu", "static_lfu", "static_lru"
MARGIN = .25


def table(rows):
    m = {}
    for o in rows:
        m.setdefault((o["workload"], o["cache_fraction"], o["condition"]), []).append(100 * np.mean(o["misses"][5:]) / o["window_requests"])
    return {k: float(np.mean(v)) for k, v in m.items()}


def summary(m):
    ws = sorted({k[0] for k in m})
    best = {(w, f): min(m[w, f, F], m[w, f, R]) for w in ws for f in (.1, .3)}
    d = lambda g: ti([np.mean([g(w, f) for f in (.1, .3)]) for w in ws])  # noqa: E731
    r = {"traces": len(ws), "minus_lfu": d(lambda w, f: m[w, f, C] - m[w, f, F]), "minus_lru": d(lambda w, f: m[w, f, C] - m[w, f, R]),
         "behind": {c: d(lambda w, f, c=c: m[w, f, c] - best[w, f]) for c in (C, F, R)},
         "worst": {c: max(m[w, f, c] - best[w, f] for w, f in best) for c in (C, F, R)},
         "cells_lru_better": sum(m[w, f, R] < m[w, f, F] for w, f in best), "cells": len(best)}
    r["closed"] = {c: 1 - r["behind"][C]["mean"] / r["behind"][c]["mean"] for c in (F, R)}
    r["margin_met"] = bool(r["behind"][C]["ci"][1] < MARGIN)
    return r


def main():
    dirs = [Path(d) for d in sys.argv[1:]]
    slow = lambda o: np.mean([x < 19000 for x in o["rps"]]) > .05  # noqa: E731
    rows = {}
    for d in dirs:
        for o in lines(d / "runs.jsonl"):
            rows[o["workload"], o["cache_fraction"], o["condition"], o["seed"]] = o
    new = table(rows.values())
    old = {(w, f, c): v for (w, f, c), v in table(lines(next((metadata.REPO / "results/r8_fresh").glob("*/runs.jsonl")))).items() if c in (C, F, R)}
    res = {"runs": len(rows), "invalid": [list(k) for k, o in rows.items() if slow(o)], "r20": summary(new), "r8a": summary(old), "both": summary({**old, **new}),
           "by_source": {s: summary({k: v for k, v in new.items() if k[0].startswith(s)}) for s in ("tencent", "alibaba")}}
    holm(res["r20"], ["minus_lfu", "minus_lru"])
    (metadata.REPO / "results/r20/r20.json").write_text(json.dumps(res, indent=1, default=float) + "\n")
    print(json.dumps(res, indent=1, default=float))


if __name__ == "__main__":
    main()
