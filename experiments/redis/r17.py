"""R17 (docs/PLAN_R17.md): python -m experiments.redis.r17 fit|run|analyse [--smoke]. `run` resumes; exits 3 when mains power is lost."""
import json
import sys
import zlib
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np

from ..common import metadata
from . import r6, r10_trace_switch as r10
from .r16 import B, FILES, T, holm, lines, sel, ti
from .replay import calibrate_maxmemory
from .server import BUILDS, RedisServer

SMOKE = "--smoke" in sys.argv
OUT = metadata.REPO / "results" / ("smoke/r17" if SMOKE else "r17")
REPS, SIZES = 3, (.1, .3)
CONDS = {**{f"redis:{c}": v for c, v in B.items()},
         "valkey:static_lfu": ["valkey-stock", {}], "valkey:stale": ["valkey-stock", {}],
         "valkey:lazy5": ["valkey-patched2", {"lru-translate": "lazy"}]}
SRC = ("docs/PLAN_R17.md", "experiments/redis/r17.py", "experiments/redis/r10_trace_switch.py", "experiments/redis/replay_batch.py",
       *FILES[2:], "experiments/redis/patches/r14-valkey-translation-v2.diff")


def mains():
    return any(p.read_text().strip() == "1" for p in Path("/sys/class/power_supply").glob("A*/online"))


def paths():
    return {c["trace"]: (T / d / f"{c['trace']}.npy", c["npy_sha256"]) for d, c in sel()}


def fit_one(a):
    r6.RedisServer = lambda variant, *x, **k: RedisServer("valkey-stock", *x, **k)
    w, f, cap, base, per_key = a
    return [w, f, cap, *r6.fit_memory(cap, r10.CFG, OUT / "server", f"fit-{w}-{f}", base, per_key)]


def fit():
    """cells.json: Redis limits from R10, Valkey limits fitted the same way on unmodified Valkey."""
    red = json.loads(next((metadata.REPO / "results/r10").glob("*/cells.json")).read_text())
    _, per_key, base = calibrate_maxmemory("valkey-stock", OUT / "server", 1, r10.CFG["value_bytes"], r10.CFG["server"])
    with ProcessPoolExecutor(6) as ex:
        val = list(ex.map(fit_one, [(w, f, cap, base, per_key) for w, f, cap, *_ in red]))
    (OUT / "cells.json").write_text(json.dumps({"redis": red, "valkey": val}) + "\n")
    print("largest relative error of the fit", max(abs(g - c) / c for _, _, c, _, g in val), "bytes per key", per_key)


def job(j):
    rep, cond, args = j
    if not mains():
        return None
    r10.CFG["conditions"] = {"static_lfu": CONDS[cond], "x": CONDS[cond]}
    w, path, f, cap, mm = args
    name = "static_lfu" if cond.endswith("static_lfu") else "x"
    d = OUT / "server" / f"{rep}-{cond.replace(':', '-')}"
    d.mkdir(exist_ok=True)
    o = r10.job((w, path, f, cap, mm, name, d, 200000 if SMOKE else None))
    return {**o, "condition": cond, "rep": rep, "cap": cap, "maxmemory": mm} if mains() else None


def key(o):
    return o["rep"], o["condition"], o["workload"], o["cache_fraction"]


def bad(o):
    return np.mean([x < .95 * r10.CFG["rate_rps"] for x in o["rps"]]) > .05


def run():
    p = paths()
    for w, (f, h) in p.items():
        assert metadata.sha256_file(f) == h, w
    cells = json.loads((OUT / "cells.json").read_text())
    if not (OUT / "metadata.json").exists():
        metadata.write(OUT / "metadata.json", metadata.collect(extra={
            "sha256": {f: metadata.sha256_file(metadata.REPO / f) for f in SRC},
            "builds": {b: metadata.redis_build_info(BUILDS / b) for b in sorted({v[0] for v in CONDS.values()})}}))
    path = OUT / "runs.jsonl"
    kept = lines(path)
    path.write_text("".join(json.dumps(o) + "\n" for o in kept))
    n = {}
    for o in kept:  # done if valid, or if already repeated once
        n[key(o)] = 2 if not bad(o) else n.get(key(o), 0) + 1
    jobs = []
    for rep in range(1 if SMOKE else REPS):
        for i in range(2 if SMOKE else len(cells["redis"])):
            js = []
            for c in CONDS:
                w, f, cap, mm, *_ = cells[c.split(":")[0]][i]
                if n.get((rep, c, w, f), 0) < 2:
                    js.append((rep, c, (w, str(p[w][0]), f, cap, mm)))
            jobs += sorted(js, key=lambda j: zlib.crc32(f"{rep}{j[1]}{j[2][0]}{j[2][2]}".encode()))
    print(len(jobs), "runs", flush=True)
    lost = again = 0
    with ProcessPoolExecutor(5) as ex, path.open("a") as fh:
        for fu in as_completed([ex.submit(job, j) for j in jobs]):
            o = fu.result()
            if o is None:
                lost += 1
                continue
            again += bad(o)
            fh.write(json.dumps(o) + "\n")
            fh.flush()
            print(*key(o), "SLOW" if bad(o) else "", flush=True)
    sys.exit(3 if lost or again else 0)


def analyse():
    rows = {key(o): o for o in lines(OUT / "runs.jsonl")}  # the repeat replaces an invalid run
    m = {k: 100 * np.mean(o["misses"][o["switch_at"]:o["switch_at"] + 10]) / r10.CFG["window_requests"] for k, o in rows.items()}
    ws = sorted({k[2] for k in m})
    full = [r for r in range(REPS) if all((r, c, w, f) in m for c in CONDS for w in ws for f in SIZES)]
    val = lambda c, w, f, reps: np.mean([m[r, c, w, f] for r in reps])  # noqa: E731
    pairs = [("redis:lazy5", "redis:pr"), ("redis:lazy15", "redis:pr"), ("redis:pr", "redis:stale"), ("valkey:lazy5", "valkey:stale"),
             ("redis:lazy5", "redis:stale"), ("redis:lazy15", "redis:stale"), ("redis:stale", "redis:static_lfu"),
             ("valkey:stale", "valkey:static_lfu"), ("valkey:lazy5", "valkey:static_lfu")]
    diff = lambda a, b, reps, fs=SIZES: ti([np.mean([val(a, w, f, reps) - val(b, w, f, reps) for f in fs]) for w in ws])  # noqa: E731
    res = {"traces": len(ws), "complete_repetitions": full, "runs": len(rows), "invalid": [list(k) for k, o in rows.items() if bad(o)],
           "all": {f"{a}-{b}": diff(a, b, full) for a, b in pairs}}
    holm(res["all"], [f"{a}-{b}" for a, b in pairs[:4]])
    res["by_rep"] = {r: {f"{a}-{b}": diff(a, b, [r])["mean"] for a, b in pairs} for r in full}
    res["by_size"] = {f: {f"{a}-{b}": diff(a, b, full, (f,)) for a, b in pairs} for f in SIZES}
    if len(full) > 1:
        res["sd_between_reps"] = {c: float(np.mean([np.std([m[r, c, w, f] for r in full], ddof=1) for w in ws for f in SIZES])) for c in CONDS}
    (OUT / "r17.json").write_text(json.dumps(res, indent=1, default=float) + "\n")
    print(json.dumps(res, indent=1, default=float))


if __name__ == "__main__":
    (OUT / "server").mkdir(parents=True, exist_ok=True)
    {"fit": fit, "run": run, "analyse": analyse}[sys.argv[1]]()
