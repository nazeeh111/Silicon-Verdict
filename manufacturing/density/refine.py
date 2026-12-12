"""Explore the three unresolved layouts with deterministic minimum cuts."""

import json
import subprocess

from manufacturing.records import digest, formatted, require

from .combine import combine, measure, verify
from .compute import HERE

OPEN = ("accumulator_area", "dual", "phase_two")


def build(path):
    subprocess.run(
        [
            "c++",
            "-std=c++17",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-O3",
            str(HERE / "refine.cpp"),
            "-o",
            str(path),
        ],
        check=True,
    )


def optimize(exe, coarse, domain, rect, metal):
    from .place import balance, trial

    w, h = domain.right, domain.top
    body = "".join(" ".join(map(str, r)) + "\n" for r in rect)
    candidates = []
    for limit in (5000, 4000, 3000):
        for variant in range(8):
            data = f"{w} {h} {len(rect)}\n{variant} {limit}\n" + body
            out = subprocess.check_output(
                [exe], input=data, text=True, timeout=720
            ).splitlines()
            full, n = map(int, out[0].split())
            items = sorted(tuple(map(int, line.split())) for line in out[1:])
            require(
                len(items) == n and full == metal + measure(items),
                "fine placement incomplete",
            )
            candidates.append(items)
    for j in (0, 1):
        candidates.append(sorted(trial(coarse, domain, rect, metal, "manual", j)[1]))
    # Redo every rejection in physical units, independently of the bit masks.
    for candidate in candidates:
        verify(candidate, rect, w, h)
    shapes, trace = combine(candidates)
    verify(shapes, rect, w, h)
    selected = sorted(balance(shapes, (37 * w * h + 99) // 100 - metal))
    verify(selected, rect, w, h)
    require(100 * (metal + measure(selected)) <= 60 * w * h, "overfilled")
    return selected, {
        "policy": "combined",
        "count": len(selected),
        "total_nm2": metal + measure(selected),
        "rectangles_sha256": digest(formatted(selected)),
        "per_scan_nm2": [metal + measure(x) for x in candidates],
        "unthinned_nm2": [metal + v for v in trace],
        "candidates_sha256": digest(formatted(candidates)),
    }


def verify_layers(key, checks):
    require(key in OPEN, "outside refinement panel")
    previous = json.loads((HERE / "diagnostics" / (key + ".json")).read_bytes())
    require(
        all(checks[k] == previous["layers"][k] for k in ("M3", "M4", "TM1")),
        "non-M2 drift",
    )
    require(
        checks["M2"]["total_nm2"] >= previous["layers"]["M2"]["total_nm2"],
        "inferior mix",
    )
