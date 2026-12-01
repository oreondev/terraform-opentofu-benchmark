#!/usr/bin/env python3
"""Print median wall time (s) per layout, size, backend, step and tool from results.csv, with the run count."""
import collections
import csv
import pathlib
import statistics

rows = collections.defaultdict(list)
with open(pathlib.Path(__file__).resolve().parent / "results.csv") as fh:
    for r in csv.DictReader(fh):
        rows[(r["layout"], int(r["resources"]), r["variant"], r["step"], r["tool"])].append(float(r["wall_s"]))

steps = ["apply_create", "plan_noop_refresh", "plan_noop_norefresh", "apply_one_change"]
print("| layout | resources | variant | step | terraform | opentofu |")
print("|---|---|---|---|---|---|")
for layout, n, variant in sorted({k[:3] for k in rows}):
    for step in steps:
        cells = []
        for tool in ("terraform", "opentofu"):
            v = rows.get((layout, n, variant, step, tool), [])
            cells.append(f"{statistics.median(v):.1f} (n={len(v)})" if v else "")
        print(f"| {layout} | {n:,} | {variant} | {step} | {cells[0]} | {cells[1]} |")
