"""Rebuild the complete technology-mapped table and decision sensitivity."""

import argparse
import csv
import hashlib
import itertools
import json
from pathlib import Path
from statistics import mean

import timing
from library import verify
from map_cells import TASKS, METHODS, MODES, OUT, render, miter, sha

NOMINAL = "tt_0"
SCENARIOS = {f"{c}_{wire}": (c, wire) for c in timing.LIB for wire in (0, 3)}
COLUMNS = "task method mapper scenario area_um2 liberty_area_um2 cells required_ps hold_margin_ps setup_path_clips hold_path_clips clipped lookups peak_load_ff".split()


def make_rows(proofs):
    paths = {}
    rows = []
    triples = list(itertools.product(TASKS, METHODS, MODES))
    if len(proofs) != len(triples):
        raise ValueError("incomplete proof set")
    for r, (task, method, mode) in zip(proofs, triples, strict=True):
        p = OUT / task / method / mode
        if (r["task"], r["method"], r["mapper"]) != (task, method, mode) or r[
            "proof"
        ] != "pass":
            raise ValueError("unproved mapping or order changed")
        dut = json.loads((p / "net.json").read_text())["modules"]["dut"]
        network = {
            "ports": dut["ports"],
            "gates": [[c["type"], c["connections"]] for c in dut["cells"].values()],
        }
        if (
            sha(render(task, method).encode()) != r["rtl"]
            or sha(miter(task).encode()) != r["proof_input"]
            or sha((p / "flow.ys").read_bytes()) != r["flow"]
            or sha(json.dumps(network, sort_keys=True).encode()) != r["net_sha256"]
            or len(network["gates"]) != r["cells"]
        ):
            raise ValueError(f"inputs changed for {task}/{method}/{mode}")
        graph = timing.design(dut)
        for scenario, (corner, ff) in SCENARIOS.items():
            result = timing.evaluate(graph, corner, ff)
            late, early = result.pop("setup"), result.pop("hold")
            paths[f"{task}/{method}/{mode}/{scenario}"] = {"setup": late, "hold": early}
            rows.append(
                dict(
                    task=task,
                    method=method,
                    mapper=mode,
                    scenario=scenario,
                    cells=r["cells"],
                    setup_path_clips=late["path_clips"],
                    hold_path_clips=early["path_clips"],
                    **result,
                )
            )
    return rows, paths


def contrast(x, y):
    if x == 0 or y == 0:
        return "tie"
    return "reversed" if x * y < 0 else "same"


def summarize(rows):
    index = {(r["task"], r["method"], r["mapper"], r["scenario"]): r for r in rows}
    frame = set(itertools.product(TASKS, METHODS, MODES, SCENARIOS))
    if index.keys() != frame or len(index) != len(rows):
        raise ValueError("incomplete or repeated frame")
    summary = {}
    for arm, modes in (("standard", ["standard"]), ("both", MODES)):
        choices = [(m, k) for k in modes for m in METHODS]
        totals = {
            k: {"same": 0, "tie": 0, "reversed": 0, "reversed_over_1pct": 0}
            for k in SCENARIOS
            if k != NOMINAL
        }
        results = {}
        for task in TASKS:
            value = {
                (j, s): float(index[task, *j, s]["required_ps"])
                for j in choices
                for s in SCENARIOS
            }
            if not all(0 < v < 1e6 for v in value.values()):
                raise ValueError("invalid delay")
            oracle = {s: min(value[j, s] for j in choices) for s in SCENARIOS}

            def loss(j, s):
                return value[j, s] / oracle[s] - 1

            def worst(j):
                return max(loss(j, s) for s in SCENARIOS)

            def ref(j):
                return value[j, NOMINAL]

            picks = {
                "direct": ("direct", "standard"),
                "conventional": min(
                    (j for j in choices if j[0] in METHODS[:4]), key=ref
                ),
                "nominal": min(choices, key=ref),
                "minimax": min(choices, key=worst),
            }
            results[task] = {
                k: {
                    "choice": "/".join(j),
                    "worst_regret": round(worst(j), 7),
                    "nominal_regret": round(loss(j, NOMINAL), 7),
                }
                for k, j in picks.items()
            }
            for a, b in itertools.combinations(choices, 2):
                for s, counts in totals.items():
                    x = ref(a) - ref(b)
                    y = value[a, s] - value[b, s]
                    kind = contrast(x, y)
                    counts[kind] += 1
                    if (
                        kind == "reversed"
                        and abs(x) > 0.01 * min(ref(a), ref(b))
                        and abs(y) > 0.01 * min(value[a, s], value[b, s])
                    ):
                        counts["reversed_over_1pct"] += 1
        summary[arm] = {
            "task_decisions": results,
            "pair_counts": totals,
            "mean_task_worst_regret": {
                k: round(mean(r[k]["worst_regret"] for r in results.values()), 7)
                for k in picks
            },
        }
    return {
        "domain": "cell_table_sensitivity_only",
        "tasks": len(TASKS),
        "case_count": len(rows),
        "setup_path_clipped": sum(int(r["setup_path_clips"]) > 0 for r in rows),
        "hold_path_clipped": sum(int(r["hold_path_clips"]) > 0 for r in rows),
        "analysis": summary,
    }


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, allow_nan=False, sort_keys=True) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT / "results")
    a = parser.parse_args()
    verify()
    proofs = json.loads((OUT / "proofs.json").read_text())
    rows, paths = make_rows(proofs["cases"])
    a.out.mkdir(parents=True, exist_ok=True)
    with (a.out / "corners.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    write_json(a.out / "proofs.json", proofs)
    write_json(OUT / "paths.json", paths)
    result = summarize(rows)
    result["paths_sha256"] = hashlib.sha256(
        (OUT / "paths.json").read_bytes()
    ).hexdigest()
    write_json(a.out / "sensitivity.json", result)
    print(
        "cases",
        len(rows),
        "setup paths with table clipping",
        result["setup_path_clipped"],
    )
    for k, s in result["analysis"].items():
        print(k, s["pair_counts"], s["mean_task_worst_regret"])


if __name__ == "__main__":
    main()
