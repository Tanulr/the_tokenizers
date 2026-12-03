"""Run every eval product against every profile and report recall per category.

A hit means the pipeline reported, for an expected condition, a flag at least as
strong as expected (confirmed > caution > uncertain). A false alarm is a
confirmed/caution flag for a condition the product should not trigger.

  python eval.py          # summary table
  python eval.py -v       # also list each miss / false alarm
"""
from __future__ import annotations

import json
import sys
import time
from collections import defaultdict
from pathlib import Path

import pipeline as P

STRENGTH = {"confirmed": 3, "caution": 2, "uncertain": 1}


def strongest(flags, condition: str) -> int:
    return max((STRENGTH[f.severity] for f in flags if f.condition == condition), default=0)


def main() -> int:
    verbose = "-v" in sys.argv
    products = json.loads((Path(__file__).parent / "eval_products.json").read_text())["products"]
    stats = defaultdict(lambda: {"exp": 0, "hit": 0, "neg": 0, "fa": 0})
    allergen = {"exp": 0, "hit": 0}
    problems, times = [], []

    for prod in products:
        product = P.from_text(prod["text"], category=prod["category"], name=prod["id"])
        for pid, profile in P.PROFILES.items():
            t0 = time.perf_counter()
            result = P.assess(product, pid)
            times.append(time.perf_counter() - t0)
            for cond in profile["conditions"]:
                got = strongest(result.flags, cond)
                for key in (prod["group"], "ALL"):
                    s = stats[key]
                    if cond in prod["expect"]:
                        s["exp"] += 1
                        s["hit"] += got >= STRENGTH[prod["expect"][cond]]
                    else:
                        s["neg"] += 1
                        s["fa"] += got >= STRENGTH["caution"]
                if prod["expect"].get(cond) == "confirmed" and cond == "tree_nut_allergy":
                    allergen["exp"] += 1
                    allergen["hit"] += got >= STRENGTH["confirmed"]
                exp = prod["expect"].get(cond)
                if exp and got < STRENGTH[exp]:
                    problems.append(f"MISS  {prod['id']:<28} {pid:<12} {cond}: expected {exp}")
                elif not exp and got >= STRENGTH["caution"]:
                    problems.append(f"FALSE {prod['id']:<28} {pid:<12} {cond}: flagged but not expected")

    print(f"{len(products)} products x {len(P.PROFILES)} profiles\n")
    print(f"{'category':<10} {'recall':>14} {'false alarms':>16}")
    for key in ["food", "skincare", "makeup", "everyday", "ALL"]:
        s = stats[key]
        rec = f"{s['hit']}/{s['exp']} ({s['hit'] / s['exp']:.0%})" if s["exp"] else "-"
        fa = f"{s['fa']}/{s['neg']}" if s["neg"] else "-"
        print(f"{key:<10} {rec:>14} {fa:>16}")
    a = allergen
    print(f"\nTree-nut confirmed recall: {a['hit']}/{a['exp']} ({a['hit'] / a['exp']:.0%})  [target >= 99%]")
    times.sort()
    print(f"Latency per assessment: median {times[len(times) // 2] * 1000:.2f} ms, max {times[-1] * 1000:.2f} ms")
    if problems:
        print(f"\n{len(problems)} problem(s)" + ("" if verbose else " (run with -v to list)"))
        if verbose:
            print("\n".join(problems))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
