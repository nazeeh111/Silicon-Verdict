"""Schedule costly evaluations of equivalent designs on finite menus of adverse cases.

Minimize the largest required period, energy or other positive cost for each
option. Unknown cells can independently take any strictly positive value.
No distribution, predictive accuracy or hardware access is assumed.
"""

import argparse
import csv
import io
import json
import re
import sys
from fractions import Fraction as Q
from pathlib import Path

PPM = 1_000_000
HEADER = "design,job,effort,period"
TOKEN = re.compile("[a-zA-Z0-9][a-zA-Z0-9_ .()+/-]{0,39}")


def need(test, reason):
    if not test:
        raise ValueError(reason)


def integer(s, minimum, maximum):
    need(
        re.fullmatch("0|[1-9][0-9]{0,11}", s) and minimum <= int(s) <= maximum,
        "invalid positive effort or nonnegative limit",
    )
    return int(s)


def parse(text):
    need(len(text) <= 3_000_000, "input too large")
    rows = csv.reader(io.StringIO(text.removeprefix("\ufeff")), strict=True)
    need(next(rows, []) == HEADER.split(","), "expected " + HEADER)
    table = {}
    names = {}
    jobs = {}
    for line in rows:
        if not line:
            continue
        name, job, effort, period = (cell.strip() for cell in line)
        need(TOKEN.fullmatch(name) and TOKEN.fullmatch(job), "use short plain codes")
        need(name == names.setdefault(name.lower(), name), "case mismatch")
        need((name, job.lower()) not in jobs, "repeated job")
        jobs[name, job.lower()] = 1
        value = None
        if period:
            need(
                re.fullmatch(
                    r"(?:[0-9]{1,80}\.[0-9]{1,40}|[0-9]{1,120}(?:/[1-9][0-9]{0,79})?)",
                    period,
                ),
                "positive period required",
            )
            value = Q(period)
            need(value > 0, "all scores must be positive")
        table.setdefault(name, {})[job] = (integer(effort, 1, PPM), value)
    need(
        2 <= len(table) <= 512 and len(jobs) <= 10000,
        "use 2–512 designs and up to 10000 jobs",
    )
    return table


def as_csv(table):
    lines = [HEADER]
    for name, items in table.items():
        for job, (effort, value) in items.items():
            lines.append(
                ",".join([name, job, str(effort), "" if value is None else str(value)])
            )
    return "\n".join(lines) + "\n"


def frontier(table, ppm=20100):
    need(type(ppm) is int and 0 <= ppm <= 10 * PPM, "limit range")
    q = Q(PPM + ppm, PPM)
    low = {
        m: max((v for _, v in items.values() if v is not None), default=Q(0))
        for m, items in table.items()
    }
    todo = {
        m: [s for s, (_, v) in items.items() if v is None] for m, items in table.items()
    }
    residual = {m: sum(table[m][j][0] for j in todo[m]) for m in table}
    completed = [m for m in table if not todo[m]]
    incumbent = min(completed, key=low.get, default=None)
    value = low.get(incumbent)
    open_rows = [m for m in table if todo[m] and (value is None or low[m] * q < value)]
    price = sum(residual[m] for m in open_rows)
    # Favorable completion. To certify i, reveal all of i and one cheap
    # value for every rival whose lower bound can still be too small.
    floor = None
    for name in table:
        charge = residual[name]
        for rival in table:
            if name == rival or low[rival] and low[name] <= q * low[rival]:
                continue
            if not todo[rival]:
                break
            charge += min(table[rival][s][0] for s in todo[rival])
        else:
            if floor is None or charge < floor[0]:
                floor = (charge, name)
    need(floor is not None and 0 <= floor[0] <= price, "cost bounds")
    safe = not open_rows
    step = None
    if not safe:
        m = min(open_rows, key=low.get)
        job = min(todo[m], key=lambda s: table[m][s][0])
        step = [m, job]
    smallest = min(low.values())
    stop_ppm = None
    if value is not None and smallest > 0:
        gap = PPM * (value / smallest - 1)
        stop_ppm = -(-gap.numerator // gap.denominator)
    return {
        "format": "filter-race-2",
        "menu": as_csv(table),
        "limit_ppm": ppm,
        "status": "choose" if safe else "test",
        "next": step,
        "choice": incumbent if safe else None,
        "completed_best": incumbent,
        "minimum_stop_ppm": stop_ppm,
        "lower": {m: str(v) for m, v in low.items()},
        "favorable_choice": floor[1],
        "best_case_effort": floor[0],
        "worst_case_effort": price,
        "unresolved": open_rows,
    }


class Usage(argparse.ArgumentParser):
    def error(self, message):
        self.exit(1, "Input error. " + message + "\n")


def main():
    cli = Usage(description=__doc__, allow_abbrev=False)
    cli.add_argument("menu", type=Path)
    cli.add_argument("--limit", action="append")
    cli.add_argument("--proof", type=Path, action="append")
    args = cli.parse_args()
    try:
        need(
            len(args.limit or []) <= 1 and len(args.proof or []) <= 1,
            "duplicate option",
        )
        ppm = integer(args.limit[0], 0, 10 * PPM) if args.limit else 20100
        need(args.menu.stat().st_size <= 3_000_000, "input size")
        out = frontier(parse(args.menu.read_text(encoding="utf-8")), ppm)
        if args.proof:
            with args.proof[0].open("x", encoding="utf8") as f:
                json.dump(out, f, indent=2, sort_keys=True)
                f.write("\n")
        if out["choice"]:
            print("Choose", out["choice"], "under the declared objective.")
        else:
            print("Next design and job", *out["next"])
            print(
                "Additional effort, best and worst cases",
                out["best_case_effort"],
                out["worst_case_effort"],
            )
        print(
            "Least tolerance for stopping now in ppm",
            out["minimum_stop_ppm"]
            if out["minimum_stop_ppm"] is not None
            else "unbounded",
        )
        print("Finite positive job table only. No hardware action.")
    except (ValueError, OSError, UnicodeError, ArithmeticError, csv.Error) as e:
        print("Rejected.", type(e).__name__, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
