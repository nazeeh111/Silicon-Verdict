"""Verify the fixed-wire Metal2 bound and the two unsuccessful perturbations."""

import argparse
import csv
import io
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from manufacturing.records import digest, formatted, require

from .. import inputs as I
from .. import oracle, patches
from .. import series as S
from . import miniature

ROOT = Path(__file__).resolve().parent
TABLE = ROOT / "regions.csv"
REPORT = ROOT / "report.json"
CHARTER = "bb5c6bd87f65df886a790ea8d946e1a0c842fa1d"
PLAN = "b4fd71f5042997ab6c08b168641fb8c6cd7a8a0a3a160f826f1b4beca27bbf44"
PREVIOUS = "08865abdee533e5a76944a070ec5faa22a1d8e6a6cf5ecd63eee26d4d792f40f"
FRAME = "a646b6f0a463030c167a8d71ae080994e2c3b93590864ca32e5f66dcb9a795a0"
TRIALS = ((255, 230, 81, 18, 0), (424, 565, 52, 8, 1))
COLUMNS = (
    "group",
    "left_nm",
    "bottom_nm",
    "right_nm",
    "top_nm",
    "supports",
    "islands",
    "fill_nm2",
    "x_method",
    "x_limit_nm2",
    "y_method",
    "y_limit_nm2",
    "upper_nm2",
    "slack_nm2",
)
SOURCES = (
    "chains.hpp",
    "chains.cpp",
    "columns.cpp",
    "interrupt.cpp",
    "miniature.py",
    "../space.hpp",
    "../axis.hpp",
)


def prepare(wires, fill):
    require(
        digest((ROOT / "plan.md").read_bytes()) == PLAN
        and digest(patches.RECORD.read_bytes()) == PREVIOUS,
        "registration or previous search changed",
    )
    frame = I.encode(wires, fill)
    require(
        digest(frame) == FRAME and S.key(fill) == patches.END,
        "different starting frame",
    )
    require(
        min(min(x, y, I.WIDTH - u, I.HEIGHT - v) for x, y, u, v in fill) >= 420, "edge"
    )
    result = S.proof(fill, wires)
    require(
        result["coverage_nm2"] == 10951141200
        and result["deficit_nm2"] == 10284240
        and result["meets"] is False
        and I.TARGET * 100 == 35 * I.WIDTH * I.HEIGHT,
        "starting density",
    )
    return frame, result


def table_bytes(rows):
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(COLUMNS)
    writer.writerows(rows)
    return out.getvalue().encode("ascii")


def groups(raw):
    """No accepted moves at this endpoint. Treat a new move as a changed result."""
    rows = []
    closed = held = slack = 0
    lines = iter(raw.decode("ascii").splitlines())
    for line in lines:
        tag, *fields = line.split()
        if tag == "final":
            require(
                list(map(int, fields)) == [len(rows), closed, held, 0, slack]
                and next(lines, None) is None,
                "group totals or trailing evidence",
            )
            return table_bytes(rows)
        require(tag == "group" and len(fields) == 14, "unexpected move or format")
        k, s, n, area, best, limit, i, a, j, b, x, y, u, v = map(int, fields)
        require(
            k == len(rows)
            and s >= 1
            and n >= 0
            and area == best
            and 0 <= area <= limit == min(a, b)
            and i in (0, 1)
            and j in (0, 1),
            "group bound",
        )
        gap = (limit - area) * 25
        slack += gap
        if not gap:
            closed += 1
            held += n
        rows.append(
            [
                k,
                5 * x,
                5 * y,
                5 * u,
                5 * v,
                s,
                n,
                area * 25,
                "chain" if i else "sections",
                a * 25,
                "chain" if j else "sections",
                b * 25,
                limit * 25,
                gap,
            ]
        )
    raise ValueError("missing group totals")


def read_table(raw):
    r = csv.reader(io.StringIO(raw.decode("ascii")))
    require(tuple(next(r, ())) == COLUMNS, "column names")
    rows = list(r)
    require(table_bytes(rows) == raw, "noncanonical region encoding")
    seen = set()
    parsed = []
    for idx, row in enumerate(rows):
        require(len(row) == len(COLUMNS), "column count")
        k, x, y, u, v, s, n, area, i, a, j, b, limit, gap = [
            label if pos in (8, 10) else int(label) for pos, label in enumerate(row)
        ]
        require(
            k == idx
            and 420 <= x < u <= I.WIDTH - 420
            and 420 <= y < v <= I.HEIGHT - 420
            and min(u - x, v - y) >= 1000
            and all(p % 5 == 0 for p in (x, y, u, v))
            and (x, y, u, v) not in seen
            and s > 0
            and n >= 0,
            "region identity",
        )
        require(
            i in ("chain", "sections")
            and j in ("chain", "sections")
            and n * 10**6 <= area <= n * 25 * 10**6
            and area <= limit == min(a, b)
            and gap == limit - area
            and all(p % 25 == 0 for p in (area, a, b)),
            "region arithmetic",
        )
        seen.add((x, y, u, v))
        parsed.append((x, y, u, v, s, n, area, i, a, j, b, limit, gap))
    return parsed


def independent(raw):
    records = {}
    lines = iter(raw.decode("ascii").splitlines())
    for line in lines:
        tag, *fields = line.split()
        if tag == "end":
            require(
                fields == [str(len(records))] and next(lines, None) is None,
                "reader census",
            )
            return records
        require(tag == "limit" and len(fields) == 10, "reader format")
        x, y, u, v, n, area, i, a, j, b = map(int, fields)
        key = (5 * x, 5 * y, 5 * u, 5 * v)
        require(
            key not in records and i in (0, 1) and j in (0, 1),
            "duplicate or invalid label",
        )
        records[key] = (
            n,
            area * 25,
            "chain" if i else "sections",
            a * 25,
            "chain" if j else "sections",
            b * 25,
        )
    raise ValueError("missing reader totals")


def reconcile(table, raw, result):
    rows = read_table(table)
    data = independent(raw)
    require({r[:4]: r[5:11] for r in rows} == data, "independent enclosure disagrees")
    n = sum(r[5] for r in rows)
    area = sum(r[6] for r in rows)
    slack = sum(r[-1] for r in rows)
    require(
        n == result["islands"]
        and I.AREA + area == result["coverage_nm2"]
        and sum(r[-2] for r in rows) == area + slack,
        "island census or area",
    )
    tight = [r for r in rows if r[-1] == 0]
    return {
        "regions": len(rows),
        "supports": sum(r[4] for r in rows),
        "tight_regions": len(tight),
        "tight_islands": sum(r[5] for r in tight),
        "tight_fill_nm2": sum(r[6] for r in tight),
        "unresolved_regions": len(rows) - len(tight),
        "fill_nm2": area,
        "ceiling_including_wires_nm2": I.AREA + area + slack,
        "possible_improvement_upper_nm2": slack,
        "proves_infeasible": I.AREA + area + slack < I.TARGET,
        "regions_sha256": digest(table),
        "independent_sha256": digest(raw),
    }


def verify_pass(raw, params, fill):
    stream = iter(raw.decode("ascii").splitlines())
    tag, *args = next(stream).split()
    require(
        tag == "pass"
        and len(args) == 8
        and list(map(int, args[:5])) == list(params)
        and int(args[5]) > 0
        and args[-2:] == ["0", "0"],
        "perturbation trial changed",
    )
    tag, *header = next(stream).split()
    require(
        tag == "final" and S.finish(stream, header) == sorted(fill),
        "unexpected layout change",
    )
    return {
        "settings": list(params),
        "attempts": int(args[5]),
        "changes": 0,
        "gain_nm2": 0,
        "output_sha256": digest(raw),
    }


def comparison(table, earlier):
    """Carry the weaker limits as a reversible, per-direction difference."""
    final = read_table(table)
    old = read_table(earlier)
    changes = []
    added = []
    for i, (a, b) in enumerate(zip(old, final, strict=True)):
        require(
            a[:8] == b[:8] and a[9] == b[9] and a[8] >= b[8] and a[10] >= b[10],
            "different regions or a weaker new limit",
        )
        if a != b:
            changes.append([i, a[8], a[10]])
        if a[-1] > 0 and b[-1] == 0:
            added.append(i)
    return {
        "method": "minimum-heights",
        "table_sha256": digest(earlier),
        "prior_limits_group_x_y_nm2": changes,
        "newly_tight_ids": added,
        "tight_regions": sum(r[-1] == 0 for r in old),
        "tight_islands": sum(r[5] for r in old if r[-1] == 0),
        "possible_improvement_upper_nm2": sum(r[-1] for r in old),
    }


def restore(table, baseline):
    records = [[idx, *r] for idx, r in enumerate(read_table(table))]
    for idx, x, y in baseline["prior_limits_group_x_y_nm2"]:
        require(0 <= idx < len(records), "weak bound identity")
        r = records[idx]
        r[9], r[11], r[12], r[13] = x, y, min(x, y), min(x, y) - r[7]
    earlier = table_bytes(records)
    require(comparison(table, earlier) == baseline, "changed comparison")
    return earlier


def document(result, table, direct, checks, searches, earlier):
    return {
        "schema": "sv-junction-1",
        "registration": CHARTER,
        "plan_sha256": PLAN,
        "previous_move_log_sha256": PREVIOUS,
        "frame_sha256": FRAME,
        "target_nm2": I.TARGET,
        "reference": result,
        "geometry": reconcile(table, direct, result),
        "comparison": comparison(table, earlier),
        "perturbations": searches,
        "reduced_grid": checks,
        "sources": {s: digest((ROOT / s).read_bytes()) for s in SOURCES},
        "physical": False,
        "integrated": False,
        "approved": False,
        "decision": "HOLD",
    }


def compile_one(directory, name, small=False):
    program = directory / (("small-" if small else "") + name)
    flags = ["-DSMALL_ORACLE"] if small else []
    subprocess.run(
        [*oracle.FLAGS, *flags, ROOT / (name + ".cpp"), "-o", program],
        check=True,
        timeout=1800,
    )
    return program


def replay(wires, fill, solve=False):
    frame, result = prepare(wires, fill)
    with TemporaryDirectory() as tmp:
        d = Path(tmp)
        print("Rebuild legal square origins and compare every enclosure", flush=True)
        directs = subprocess.check_output(
            [compile_one(d, "columns")], input=frame, timeout=7200
        )
        table = TABLE.read_bytes()
        summary = reconcile(table, directs, result)
        if solve:
            print(
                "Test both algorithms and enumerate all legal subsets on small grids",
                flush=True,
            )
            checks = miniature.check(
                compile_one(d, "chains", True), compile_one(d, "columns", True)
            )
            print(
                "Enumerate maximal supports and trace each relaxed optimum", flush=True
            )
            chains = compile_one(d, "chains")
            earlier = groups(
                subprocess.check_output(
                    [chains, "--minimum-heights"], input=frame, timeout=7200
                )
            )
            raw = subprocess.check_output([chains], input=frame, timeout=7200)
            require(groups(raw) == table, "support enumeration changed")
            worker = compile_one(d, "interrupt")
            passes = []
            for params in TRIALS:
                raw = subprocess.check_output(
                    [worker, *map(str, params)], input=frame, timeout=7200
                )
                passes.append(verify_pass(raw, params, fill))
            body = document(result, table, directs, checks, passes, earlier)
            require(formatted(body) == REPORT.read_bytes(), "full comparison changed")
        else:
            import json

            saved = json.loads(REPORT.read_bytes())
            body = document(
                result,
                table,
                directs,
                saved["reduced_grid"],
                saved["perturbations"],
                restore(table, saved["comparison"]),
            )
            require(formatted(body) == REPORT.read_bytes(), "archived evidence changed")
        print(summary, result, "HOLD", flush=True)
        return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument(
        "--solve",
        action="store_true",
        help="Also repeat both searches and the reduced-grid enumeration",
    )
    options = parser.parse_args()
    replay(*patches.run(options.fetch), solve=options.solve)
