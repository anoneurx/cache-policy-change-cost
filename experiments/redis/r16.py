"""R16 (docs/PLAN_R16.md): python -m experiments.redis.r16 fetch|a|b|analyse [--smoke]"""
import json
import subprocess
import sys
import zlib
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
from scipy import stats as st

from ..common import metadata
from . import r10_trace_switch as r10
from .r14 import CFG, DIR
from .r2_translation import part_a_job
from .server import BUILDS
from .workloads import moretraces, realtraces

SMOKE = "--smoke" in sys.argv
OUT = metadata.REPO / "results" / ("smoke/r16" if SMOKE else "r16")
T = Path(__file__).resolve().parent / "traces"
UP = {"name": "lru_to_lfu", "from": "allkeys-lru", "to": "allkeys-lfu"}
SEEDS = range(4001, 4011)
K = lambda k, **x: ["patched6", "lazy", {"lru-translate-max": k, **x}]  # noqa: E731
A = {"lru_to_lfu": {"static_warm": ["stock", None], "stock": ["stock", None], "pr": ["prfix", None],
                    "const5": K(5, **{"lru-translate-rank": "no"}), "lazy5": K(5), "lazy15": K(15)},
     "lfu_to_lru": {"static_warm": ["stock", None], "stock": ["stock", None], "pr": ["prfix", None], "lazy": K(15)}}
B = {"static_lfu": ["stock", {}], "stale": ["stock", {}], "pr": ["prfix", {}],
     "lazy5": ["patched6", {"lru-translate": "lazy", "lru-translate-max": 5}],
     "lazy15": ["patched6", {"lru-translate": "lazy", "lru-translate-max": 15}]}
FILES = ("docs/PLAN_R16.md", "experiments/redis/r16.py", "experiments/redis/patches/r16-redis-pr15479-backport.diff",
         "experiments/redis/patches/r16-redis-translation-v6.diff")


def lines(p):
    out = []
    for x in p.read_text().splitlines() if p.exists() else []:
        try:
            out.append(json.loads(x))
        except json.JSONDecodeError:  # torn by a shutdown
            pass
    return out


def pool(jobs, fn, path, workers, done, key):
    kept = lines(path)
    path.write_text("".join(json.dumps(o) + "\n" for o in kept))
    have = {done(o) for o in kept}
    jobs = [j for j in jobs if key(j) not in have]
    print(len(jobs), "runs", flush=True)
    with ProcessPoolExecutor(workers) as ex, path.open("a") as f:
        for fu in as_completed([ex.submit(fn, j) for j in jobs]):
            o = fu.result()
            f.write(json.dumps(o) + "\n")
            f.flush()
            print(done(o), flush=True)


def job_a(j):
    d, seed, cond = j
    cfg = dict(CFG, conditions=A[d["name"]])
    if SMOKE:
        cfg.update(windows_before_switch=3, windows_after_switch=2)
    (OUT / "server").mkdir(parents=True, exist_ok=True)
    return part_a_job((cfg, seed, d, cond, OUT / "server"))


def sel():
    for d in ("real", "r6"):
        for c in json.loads((T / d / "selection.json").read_text())["candidates"]:
            if c["selected"]:
                yield d, c


def fetch():
    tree = json.loads(subprocess.run(["gh", "api", f"repos/twitter/cache-trace/git/trees/{realtraces.COMMIT}?recursive=1"],
                                     capture_output=True, check=True).stdout)["tree"]
    blobs = {int(e["path"][-3:]): e["sha"] for e in tree if e["path"].startswith("samples/2020Mar/cluster")}
    for d, c in sel():
        p = T / d / f"{c['trace']}.npy"
        if not p.exists():
            if c["source"] == "twitter":
                n = int(c["trace"][-3:])
                np.save(p, realtraces.twitter(n, blobs[n])[0])
            else:
                f = f"2007_msr/{c['trace']}" if c["source"] == "msr" else f"2015_cloudphysics/{c['trace'][6:]}"
                n = c["requests"]
                moretraces.REQ = n
                key = c.get("file") or f"cache_dataset_oracleGeneral/{f}.oracleGeneral{'.bin' if c["source"] == "cloudphysics" else ''}.zst"
                np.save(p, moretraces.fetch(key)[0])
        ok = metadata.sha256_file(p) == c["npy_sha256"]
        print(c["trace"], "ok" if ok else "MISMATCH", flush=True)


def run_b():
    r10.CFG["conditions"] = B
    cells = json.loads(next((metadata.REPO / "results/r10").glob("*/cells.json")).read_text())
    paths = {c["trace"]: T / d / f"{c['trace']}.npy" for d, c in sel()}
    for d, c in sel():
        assert metadata.sha256_file(paths[c["trace"]]) == c["npy_sha256"], c["trace"]
    (OUT / "server_b").mkdir(exist_ok=True)
    jobs = [(w, str(paths[w]), f, cap, mm, c, OUT / "server_b", 200000 if SMOKE else None)
            for w, f, cap, mm, *_ in (cells[:2] if SMOKE else cells) for c in B]
    jobs.sort(key=lambda j: (j[0], j[2], zlib.crc32(f"{j[0]}{j[2]}{j[5]}".encode())))
    pool(jobs, job_b, OUT / "b.jsonl", 5, lambda o: (o["workload"], o["cache_fraction"], o["condition"]), lambda j: (j[0], j[2], j[5]))


def job_b(j):
    r10.CFG["conditions"] = B
    return r10.job(j)


def ti(x):
    x = np.asarray(x, float)
    t = st.ttest_1samp(x, 0)
    ci = t.confidence_interval(.95)
    return {"n": len(x), "mean": x.mean(), "ci": [ci.low, ci.high], "p": t.pvalue, "below_zero": int((x < 0).sum())}


def holm(d, keys):
    m = 0
    for i, k in enumerate(sorted(keys, key=lambda k: d[k]["p"])):
        m = max(m, min(1, (len(keys) - i) * d[k]["p"]))
        d[k]["p_holm"] = m


def analyse():
    res = {}
    a = lines(OUT / "a.jsonl")
    if a:
        m = {(o["direction"], o["condition"], o["seed"]): 100 * np.mean([r["miss_ratio"] for r in o["rows"] if r["after_switch_index"] >= 0]) for o in a}
        r = {"runs": len(a), "invalid": [[o["direction"], o["condition"], o["seed"]] for o in a
                                         if np.mean([w["achieved_rps"] < .95 * CFG["rate_rps"] for w in o["rows"]]) > .05]}
        for d in A:
            r[d] = {"mean": {c: np.mean([m[d, c, s] for s in SEEDS]) for c in A[d]},
                    "windows": {c: np.mean([[100 * w["miss_ratio"] for w in o["rows"] if w["after_switch_index"] >= -5]
                                            for o in a if (o["direction"], o["condition"]) == (d, c)], axis=0).tolist() for c in A[d]}}
            for x in A[d]:
                for y in ("static_warm", "stock", "pr", "const5"):
                    if x != y and y in A[d]:
                        r[d][f"{x}-{y}"] = ti([m[d, x, s] - m[d, y, s] for s in SEEDS])
        flat = {"u5": r["lru_to_lfu"]["lazy5-pr"], "u15": r["lru_to_lfu"]["lazy15-pr"], "d": r["lfu_to_lru"]["lazy-pr"]}
        holm(flat, list(flat))
        res["a"] = r
    b = lines(OUT / "b.jsonl")
    if b:
        n = r10.CFG["window_requests"]
        m = {(o["workload"], o["cache_fraction"], o["condition"]): 100 * np.mean(o["misses"][o["switch_at"]:o["switch_at"] + 10]) / n for o in b}
        ws = sorted({k[0] for k in m})
        r = {"runs": len(b), "invalid": [[o["workload"], o["cache_fraction"], o["condition"]] for o in b
                                         if np.mean([x < .95 * r10.CFG["rate_rps"] for x in o["rps"]]) > .05]}
        for tag, fs in (("all", (.1, .3)), ("0.1", (.1,)), ("0.3", (.3,))):
            r[tag] = {f"{x}-{y}": ti([np.mean([m[w, f, x] - m[w, f, y] for f in fs]) for w in ws])
                      for x, y in (("lazy5", "pr"), ("lazy15", "pr"), ("pr", "stale"), ("lazy5", "stale"), ("lazy15", "stale"),
                                   ("stale", "static_lfu"), ("pr", "static_lfu"), ("lazy5", "static_lfu"), ("lazy15", "static_lfu"))}
        holm(r["all"], ["lazy5-pr", "lazy15-pr", "pr-stale"])
        r["cells"] = {f"{w}|{f}": {c: m[w, f, c] for c in B} for w in ws for f in (.1, .3)}
        res["b"] = r
    (OUT / "r16.json").write_text(json.dumps(res, indent=1, default=float) + "\n")
    for k, v in res.items():
        print(k, json.dumps({x: y for x, y in v.items() if x != "cells"}, indent=1, default=float))


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    cmd = sys.argv[1]
    if cmd in "ab" and not (OUT / f"metadata_{cmd}.json").exists():
        metadata.write(OUT / f"metadata_{cmd}.json", metadata.collect(seeds=[*SEEDS], extra={
            "sha256": {f: metadata.sha256_file(metadata.REPO / f) for f in FILES},
            "builds": {b: metadata.redis_build_info(BUILDS / b) for b in ("stock", "prfix", "patched6")}}))
    if cmd == "a":
        pool([(d, s, c) for s in (SEEDS[:1] if SMOKE else SEEDS) for d in (UP, DIR) for c in A[d["name"]]], job_a, OUT / "a.jsonl", 8,
             lambda o: (o["direction"], o["seed"], o["condition"]), lambda j: (j[0]["name"], j[1], j[2]))
    else:
        {"b": run_b, "fetch": fetch, "analyse": analyse}[cmd]()
