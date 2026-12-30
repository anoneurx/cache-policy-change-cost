"""R20: 50 further block traces (docs/PLAN_R20.md): the rule and order of R7a and R8a, without any volume those two examined.
Usage: python -m experiments.redis.workloads.r20traces"""
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from ...common import metadata
from . import moretraces as mt
from . import realtraces as rt

DIR = mt.DIR.parent / "r20"
KEEP, LOOK = 25, 300
SOURCES = ("tencent", "alibaba")
FILES = ("docs/PLAN_R20.md", "experiments/redis/configs/r20.yaml", "experiments/redis/r6.py", "experiments/redis/r20.py", "experiments/redis/ledger.py",
         "experiments/redis/workloads/r20traces.py", "experiments/redis/patches/r16-redis-translation-v6.diff")


def examined():
    return {c["file"] for d in ("r7", "r8") for c in json.loads((mt.DIR.parent / d / "selection.json").read_text())["candidates"]}


def collect(src):
    log = DIR / f"{src}.jsonl"
    seen = [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []
    old = examined()
    full = mt.order(src, mt.listing(mt.FOLDER[src]))
    n = sum(k in old for k in full)
    assert set(full[:n]) <= old, "the earlier runs did not examine a prefix of the list"
    todo = full[n:n + LOOK]
    with ThreadPoolExecutor(4) as ex, log.open("a") as fh:
        i = len(seen)
        while i < len(todo) and sum(e["selected"] for e in seen) < KEEP:
            part = todo[i:i + 4]
            for key, (ids, sha) in zip(part, ex.map(mt.fetch, part)):
                if sum(e["selected"] for e in seen) >= KEEP:
                    break
                d = len(np.unique(ids))
                name = f"{src}_{key.split('/')[-1].split('.')[0].replace('tencentBlock_', '').replace('alibabaBlock_', '')}"
                e = {"trace": name, "source": src, "file": key, "requests": len(ids), "distinct": d, "source_sha256": sha,
                     "selected": len(ids) >= mt.REQ and d / max(1, len(ids)) <= rt.MAX_DISTINCT}
                if e["selected"]:
                    np.save(DIR / f"{name}.npy", ids)
                    e["npy_sha256"] = metadata.sha256_file(DIR / f"{name}.npy")
                seen.append(e)
                fh.write(json.dumps(e) + "\n")
                fh.flush()
                print(name, len(ids), d, e["selected"], flush=True)
            i = len(seen)
    return seen


def main():
    DIR.mkdir(parents=True, exist_ok=True)
    p = DIR / "plan_sha256.json"
    if not p.exists():
        p.write_text(json.dumps({f: metadata.sha256_file(metadata.REPO / f) for f in FILES}, indent=1) + "\n")
    c = []
    for s in SOURCES:
        c += collect(s)
    (DIR / "selection.json").write_text(json.dumps({"rule": {"first_requests": mt.REQ, "max_distinct_per_request": rt.MAX_DISTINCT,
                                                             "keep_per_source": KEEP, "continues": "R8a"}, "candidates": c}, indent=1) + "\n")
    print({s: (sum(e["selected"] for e in c if e["source"] == s), sum(e["source"] == s for e in c)) for s in SOURCES})


if __name__ == "__main__":
    main()
