"""LaTeX rows for the paper from results/r17/r17.json: python -m experiments.redis.r17_table [r17.json]"""
import json
import sys
from pathlib import Path

from ..common.metadata import REPO

NAMES = {"pr": "proposal", "lazy5": "layer, $K=5$", "lazy15": "layer, $K=15$", "stale": "unmodified", "static_lfu": "static LFU"}


def table(r):
    out = [r"\begin{tabular}{@{}llrrr@{}}", r"\toprule",
           r"Server & Comparison & Difference (95\% CI) & $p$ & Better on \\", r"\midrule"]
    for k, v in r["all"].items():
        a, b = k.split("-", 1)
        s, a = a.split(":")
        p = v.get("p_holm")
        ps = "" if p is None else "$<0.001$" if p < .001 else f"{p:.3f}"
        lo, hi = v["ci"]
        out.append(f"{s.capitalize()} & {NAMES[a]} $-$ {NAMES[b.split(':')[1]]} & ${v['mean']:+.2f}$ $[{lo:.2f}, {hi:.2f}]$ & {ps} & {v['below_zero']}/{v['n']} \\\\")
    return "\n".join(out + [r"\bottomrule", r"\end{tabular}"]) + "\n"


if __name__ == "__main__":
    print(table(json.loads(Path(sys.argv[1] if len(sys.argv) > 1 else REPO / "results/r17/r17.json").read_text())), end="")
