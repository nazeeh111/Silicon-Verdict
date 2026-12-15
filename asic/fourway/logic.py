"""Independent scoreboard, monitor invariants and mapped/routed state proofs."""

import argparse
import json
import subprocess
from pathlib import Path

from asic.accumulator import proof as mapped
from asic.recurrence import proof as cut
from characterization.library import verify
from manufacturing.records import digest, formatted, require

from . import stage as s

BANKS = {False: (0, 1, 1, 0, 2, 3, 3, 2), True: (1, 0, 0, 1, 3, 2, 2, 3)}


def monitor(q, n):
    """A 16-bit ring formed by the byte and its complement."""
    ring = q + 256 * (255 - q)
    k = n % 16
    return ((ring << k) | (ring >> (16 - k))) & 255


def monitor_test():
    for b in range(256):
        v = b
        w = b
        for k in range(17):
            require(v == monitor(b, k) and w == monitor(b, -k), "clock ring")
            require((v == b) == (w == b) == (k in (0, 16)), "aliased pulse")
            v = 2 * (v % 128) + int(v < 128)
            w = w // 2 + 128 * int(not w % 2)
        require(monitor(b, 8) == 255 - b, "half cycle")
    return {"preloads": 256, "period": 16, "directions": 2}


def role(mode, lane):
    return BANKS[s.VARIANTS[mode][0]][lane - 6]


def expected(mode, lane, a, q, n, mask):
    """Closed form in Python. No structural generator operations."""
    require(
        mode in s.VARIANTS
        and 0 <= lane < 15
        and 0 <= a < 256
        and 0 <= q < 256
        and 0 <= mask < 16
        and 0 <= n <= 16,
        "trial",
    )
    if n == 0:
        return q
    if lane in (0, 5):
        return a if lane == 0 else 255 - a
    if lane in (1, 14):
        return q ^ (a if n % 2 else 0)
    if lane in (2, 3):
        return monitor(q, n if lane == 2 else -n)
    if lane == 4:
        return 255 - q if n % 2 else q
    if (mask >> role(mode, lane)) & 1:
        return (q * 25**n + 21 * a * ((25**n - 1) // 24)) % 256
    return q


def answer(mode, a, q, n, mask=15, individual=False):
    result = [
        expected(mode, k, a, (q + 37 * k) % 256 if individual else q, n, mask)
        for k in range(15)
    ]
    return result + [160 + (1 << min(n, 3)) - 1]


def reference(mode):
    def gold(lane, q):
        if lane in (2, 3, 4, 5):
            return {
                2: f"({q}*2+1-({q}>>7))",
                3: f"({q}>>1)+128*(1-({q}&1))",
                4: f"255-{q}",
                5: "255-ui_in",
            }[lane]
        return f"addr_test[{role(mode, lane)}] ? 8'd21*ui_in + 8'd25*{q} : {q}"

    return gold


def proof(mode, text, dest, workers=2):
    rec = cut.prove(text, dest, workers=workers, expression=reference(mode))
    require(
        len(rec["property"]) == 22
        and rec["property"]["joint"] == "proved"
        and sum(x == "counterexample" for x in rec["property"].values()) == 5,
        "claims",
    )
    return rec


def simulation(work, sources, count):
    subprocess.run(
        ["iverilog", "-g2012", "-s", "tb", "-o", "sim.vvp", *sources, "test/tb.sv"],
        cwd=work,
        check=True,
        timeout=600,
    )
    run = subprocess.run(
        ["vvp", "sim.vvp", f"+n={count}"],
        cwd=work,
        check=True,
        text=True,
        capture_output=True,
        timeout=7200,
    )
    n = count + 532
    verdict = f"PASS trials={n} checks={n * 128} guards=37"
    require(verdict in run.stdout.splitlines(), run.stdout[-500:])
    rejects = []
    for j in (1, 2, 3):
        p = subprocess.run(
            ["vvp", "sim.vvp", "+n=1", f"+fault={j}"],
            cwd=work,
            capture_output=True,
            text=True,
            timeout=240,
            check=False,
        )
        require(
            p.returncode != 0 and "trial=1 lane=" in p.stdout and "FATAL:" in p.stdout,
            "missing mutation",
        )
        rejects.append(j)
    print(verdict, "fault controls", rejects, flush=True)
    return {"trials": n, "checks": n * 128, "guards": 37, "wrong_controls": rejects}


def check(mode, dest, n, fetch=False, workers=2):
    verify(fetch)
    root = s.stage(mode, dest)
    controls = monitor_test()
    report = simulation(root, ["src/project.v"], n)
    results = mapped.mapping(
        root, checker=lambda text, d: proof(mode, text, d, workers)
    )
    record = {
        "schema": "sv-four-logic-1",
        "mode": mode,
        "programs": digest(s.INPUTS.read_bytes()),
        "physical": False,
        "approved": False,
        "monitors": controls,
        "simulated": report,
        "combination": results,
        "example": [answer(mode, *s.TARGET, i) for i in range(4)],
    }
    (root / "logic.json").write_bytes(formatted(record))
    print(json.dumps(record, sort_keys=True), flush=True)
    return record


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=s.VARIANTS)
    p.add_argument("dest", type=Path)
    p.add_argument("--exhaustive", action="store_true")
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--workers", type=int, choices=(1, 2, 3, 4), default=2)
    a = p.parse_args()
    check(a.mode, a.dest, 65536 if a.exhaustive else 256, a.fetch, a.workers)
