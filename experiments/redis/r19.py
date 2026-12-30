"""R19 (docs/PLAN_R19.md): python -m experiments.redis.r19 pilot|run|analyse
Two situations that R16 did not test: a visit to LRU and back, and a server so slow that keys are read long after the switch."""
import json
import sys
import time
import zlib
from concurrent.futures import ProcessPoolExecutor, as_completed

import numpy as np

from ..common import metadata
from . import replay
from .r14 import CFG
from .r16 import holm, lines, ti
from .r17 import mains, paths
from .server import BUILDS
from .workloads import hotset

F, R = "allkeys-lfu", "allkeys-lru"
B = {"static_lfu": ("stock", {}), "stock": ("stock", {}), "pr": ("prfix", {}), "layer": ("patched6", {"lru-translate": "lazy", "lru-translate-max": 5}),
     "layer7": ("patched7", {"lru-translate": "lazy", "lru-translate-max": 5, "lru-translate-stamp-read": "yes"})}
WIN = 10  # seconds
W = CFG["workload"]


def job(a):
    """One run. visit: LFU for `pre` windows, LRU for `visit`, LFU for `post`. slow: LRU for `pre`, LFU for `post`."""
    kind, x, rate, decay, pre, post, seed, cond, out = a
    n = rate * WIN
    sched = [F] * pre + [R] * x + [F] * post if kind == "visit" else [R] * pre + [F] * post
    if cond == "static_lfu":
        sched = [F] * len(sched)
    hot = hotset.hot_set(seed, W["keyspace"], W["hot_keys"])
    d = out / "server" / f"{kind}-{x}-{rate}-{decay}-{cond}-{seed}"
    d.mkdir(parents=True, exist_ok=True)
    rows, sw, _ = replay.replay(
        variant=B[cond][0], run_dir=d, name="s", settings={**CFG["server"], "lfu-decay-time": decay, **B[cond][1]}, controller=replay.Schedule(sched),
        window_keys=lambda i: hotset.window_requests(seed, i, n, W["keyspace"], hot, W["hot_fraction"]),
        n_windows=len(sched), rate=rate, batch=max(1, rate // 50), value_bytes=W["value_bytes"])
    return {"kind": kind, "x": x, "rate": rate, "decay": decay, "pre": pre, "post": post, "seed": seed, "condition": cond,
            "misses": [r["misses"] for r in rows], "requests": n, "rps": [round(r["achieved_rps"], 1) for r in rows],
            "evicted": [r["evicted_keys"] for r in rows], "switch_windows": [s["window"] for s in sw], "t_end_unix": rows[-1]["t_end_unix"]}


KEY = ("kind", "x", "rate", "decay", "seed", "condition")


def pool(jobs, path, workers):
    kept = lines(path)
    path.write_text("".join(json.dumps(o) + "\n" for o in kept))
    have = {tuple(o[k] for k in KEY) for o in kept}
    jobs = [j for j in jobs if (j[0], j[1], j[2], j[3], j[6], j[7]) not in have]
    print(len(jobs), "runs", flush=True)
    with ProcessPoolExecutor(workers) as ex, path.open("a") as fh:
        for fu in as_completed([ex.submit(job, j) for j in jobs]):
            o = fu.result()
            fh.write(json.dumps(o) + "\n")
            fh.flush()
            print(*(o[k] for k in KEY), flush=True)


def pilot():
    """Design runs on seeds of R5a; not a result."""
    out = metadata.REPO / "results/r19_design"
    out.mkdir(parents=True, exist_ok=True)
    jobs = [("visit", v, 5000, 1, 20, 12, 101, c, out) for v in (3, 6, 12) for c in B]
    jobs += [("slow", 0, r, d, 60, 60, 101, c, out) for r, d in ((1000, 1), (500, 1), (500, 10)) for c in B]
    jobs.sort(key=lambda j: (j[0] == "visit", j[2]))
    pool(jobs, out / "runs.jsonl", 20)


def pilot2():
    """Design runs for v7, light load, seeds of R5a."""
    out = metadata.REPO / "results/r19_design"
    jobs = [("slow", 0, r, d, 60, 60, 101, "layer7", out) for r, d in ((1000, 1), (500, 1), (500, 10))]
    jobs += [("slow", 0, 500, 1, 60, 60, s, c, out) for s in (102, 103) for c in B]
    pool(jobs, out / "runs.jsonl", 13)



SEEDS = range(5001, 5011)
OUT = metadata.REPO / "results/r19"
FILES = ("docs/PLAN_R19.md", "experiments/redis/r19.py", "experiments/redis/patches/r16-redis-pr15479-backport.diff",
         "experiments/redis/patches/r16-redis-translation-v6.diff")
CONDS = ("static_lfu", "stock", "pr", "layer")
PARTS = {"a": (("visit", 6, 5000, 1, 20, 12), 8), "b": (("slow", 0, 500, 1, 60, 60), 13)}
VISIT, AFTER = 5, 10  # windows of part c


def meta(part):
    p = OUT / f"metadata_{part}.json"
    if not p.exists():
        metadata.write(p, metadata.collect(seeds=[*SEEDS], extra={
            "sha256": {f: metadata.sha256_file(metadata.REPO / f) for f in FILES},
            "builds": {b: metadata.redis_build_info(BUILDS / b) for b in ("stock", "prfix", "patched6")}}))


def on_mains(fn, a):
    while not mains():
        time.sleep(10)
    return {**fn(a), "mains_at_end": mains()}


def go(jobs, fn, path, workers, key, slow):
    """Resumes; an invalid run is repeated once and the repeat counts."""
    kept, n = lines(path), {}
    path.write_text("".join(json.dumps(o) + "\n" for o in kept))
    for o in kept:
        n[key(o)] = n.get(key(o), 0) + 1 if slow(o) else 2
    todo = [j for k, j in jobs if n.get(k, 0) < 2]
    print(len(todo), "runs", flush=True)
    bad = 0
    with ProcessPoolExecutor(workers) as ex, path.open("a") as fh:
        for fu in as_completed([ex.submit(on_mains, fn, j) for j in todo]):
            o = fu.result()
            bad += slow(o)
            fh.write(json.dumps(o) + "\n")
            fh.flush()
            print(*key(o), "SLOW" if slow(o) else "", flush=True)
    return bad


def slow_run(o, rate):
    return bool(np.mean([x < .95 * rate for x in o["rps"]]) > .05)


def run(part):
    OUT.mkdir(parents=True, exist_ok=True)
    meta(part)
    s, workers = PARTS[part]
    jobs = [((q, c), (*s, q, c, OUT)) for q in SEEDS for c in CONDS]
    jobs.sort(key=lambda j: (j[0][0], zlib.crc32(f"{j[0]}".encode())))
    for _ in range(2):
        if not go(jobs, job, OUT / f"{part}.jsonl", workers, lambda o: (o["seed"], o["condition"]), lambda o: slow_run(o, s[2])):
            break


def trace_job(a):
    from . import r10_trace_switch as r10
    from . import replay_batch as rb
    w, path, f, cap, mm, c, rep = a
    C, n = r10.CFG, r10.CFG["window_requests"]
    ids = r10.ids_of(path)
    at, k = len(ids) // n // 2, len(ids) // n
    assert at + AFTER <= k
    sched = [F] * k if c == "static_lfu" else [F] * at + [R] * VISIT + [F] * (k - at - VISIT)
    d = OUT / "server" / f"c-{c}-{rep}"
    d.mkdir(parents=True, exist_ok=True)
    rows, sw = rb.replay(variant=B[c][0], run_dir=d, name=f"{w}-{f}", settings=dict(C["server"], maxmemory=mm, **B[c][1]), controller=replay.Schedule(sched),
                         window_keys=lambda i: ids[i * n:(i + 1) * n], n_windows=k, rate=C["rate_rps"], batch=C["batch"], per_call=C["per_call"],
                         value_bytes=C["value_bytes"])
    return {"workload": w, "cache_fraction": f, "condition": c, "rep": rep, "switch_at": at, "misses": [r["misses"] for r in rows],
            "rps": [round(r["achieved_rps"]) for r in rows], "keys": [r["keys"] for r in rows], "switch_windows": [x["window"] for x in sw],
            "t_end_unix": rows[-1]["t_end_unix"]}


def traces():
    OUT.mkdir(parents=True, exist_ok=True)
    meta("c")
    p = paths()
    for w, (f, h) in p.items():
        assert metadata.sha256_file(f) == h, w
    cells = json.loads((metadata.REPO / "results/r17/cells.json").read_text())["redis"]
    jobs = [((w, f, c, rep), (w, str(p[w][0]), f, cap, mm, c, rep)) for rep in range(2) for w, f, cap, mm, *_ in cells for c in CONDS]
    jobs.sort(key=lambda j: (j[0][3], j[0][0], j[0][1], zlib.crc32(f"{j[0]}".encode())))
    if "--smoke" in sys.argv:
        jobs = jobs[:4]
        print([{k: v for k, v in trace_job(j).items() if k != "keys"} for _, j in jobs])
        return
    for _ in range(2):
        if not go(jobs, trace_job, OUT / "c.jsonl", 5, lambda o: (o["workload"], o["cache_fraction"], o["condition"], o["rep"]), lambda o: slow_run(o, 20000)):
            break


def diffs(m, units):
    return {f"{a}-{b}": ti([m[a, u] - m[b, u] for u in units]) for a in CONDS for b in CONDS if a != b}


def analyse():
    res = {}
    for part, (s, _) in PARTS.items():
        rows = {(o["condition"], o["seed"]): o for o in lines(OUT / f"{part}.jsonl")}
        pre, n = s[4], s[2] * WIN
        cut = {"all": (pre, None)}
        if part == "a":
            cut.update(visit=(pre, pre + s[1]), back=(pre + s[1], None))
        res[part] = {"runs": len(rows), "invalid": [list(k) for k, o in rows.items() if slow_run(o, s[2])],
                     "windows": {c: np.mean([[100 * x / n for x in rows[c, q]["misses"]] for q in SEEDS], axis=0).tolist() for c in CONDS}}
        for k, (i, j) in cut.items():
            res[part][k] = diffs({key: 100 * float(np.mean(o["misses"][i:j])) / n for key, o in rows.items()}, SEEDS)
    rows = {(o["condition"], o["workload"], o["cache_fraction"], o["rep"]): o for o in lines(OUT / "c.jsonl")}
    ws = sorted({k[1] for k in rows})
    res["c"] = {"runs": len(rows), "traces": len(ws), "invalid": [list(k) for k, o in rows.items() if slow_run(o, 20000)]}
    for k, (i, j), fs in (("all", (0, AFTER), (.1, .3)), ("visit", (0, VISIT), (.1, .3)), ("back", (VISIT, AFTER), (.1, .3)),
                          ("0.1", (0, AFTER), (.1,)), ("0.3", (0, AFTER), (.3,))):
        val = lambda c, w: np.mean([np.mean(rows[c, w, f, r]["misses"][rows[c, w, f, r]["switch_at"] + i:rows[c, w, f, r]["switch_at"] + j]) / 200  # noqa: E731,B023
                                    for f in fs for r in (0, 1)])
        res["c"][k] = diffs({(c, w): val(c, w) for c in CONDS for w in ws}, ws)
    prim = {k: res[k]["all"]["layer-pr"] for k in "abc"}
    holm(prim, list(prim))
    (OUT / "r19.json").write_text(json.dumps(res, indent=1, default=float) + "\n")
    for k, v in res.items():
        print(k, "runs", v["runs"], "invalid", v["invalid"])
        for q in ("all", "visit", "back", "0.1", "0.3"):
            for c in ("layer-pr", "layer-stock", "pr-stock", "stock-static_lfu", "layer-static_lfu", "pr-static_lfu") if q in v else ():
                e = v[q][c]
                print("  %-5s %-18s %+.3f [%.3f, %.3f] p=%.2g holm=%s below %d/%d" % (q, c, e["mean"], *e["ci"], e["p"], e.get("p_holm"), e["below_zero"], e["n"]))


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd in PARTS:
        run(cmd)
    else:
        {"pilot": pilot, "pilot2": pilot2, "c": traces, "analyse": analyse}[cmd]()
