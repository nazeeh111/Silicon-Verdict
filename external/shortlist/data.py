"""Split public DaRUS labels without reading a target response during issue."""

import csv
import hashlib
import io
import json
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

from external.anchors import data as old

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1]
RECORDS = HERE / "records"
EXPORT = BASE / "build" / "shortlist"
ARCHIVE = HERE.parent / "darus"
SPLIT = HERE.parent / "anchors"
TRAIN = (1, 2, 3, 4, 5)
HELD = (6, 7, 8, 9, 10)
VOLTAGES = tuple(range(72, 89))
CAL = ((73, -180, 20), (73, -20, 180), (87, -180, 180), (87, -20, 20))
PANELS = ("reference", "disagreement")
CREDIT = old.CREDIT
need = old.require
encode = old.encode
digest = old.digest
pretty = old.content


def prior(path):
    with path.open(encoding="ascii", newline="") as f:
        rows = csv.reader(f)
        next(rows)
        return {tuple(map(int, r[1:4])) for r in rows}


@lru_cache(maxsize=1)
def allocation():
    old.check_files()
    first = prior(ARCHIVE / "data/fit.csv")
    second = prior(SPLIT / "records/fit.csv")
    banned = first | second
    need(
        len(first) == 359 and len(second) == 231 and len(banned) == 590, "prior sample"
    )
    need(not banned.intersection(CAL), "reused calibration")
    banned.update(CAL)
    sets = {}
    for v in VOLTAGES:

        def key(t, supply=v):
            _, x, y = t
            return hashlib.sha256(
                f"sv-shortlist-1|{supply}|{x}|{y}".encode("ascii")
            ).digest(), t

        candidates = (
            (v, x, y)
            for x in range(-199, 1)
            for y in range(200)
            if (x or y) and (v, x, y) not in banned
        )
        sets[v] = tuple(sorted(candidates, key=key)[:80])
    return sets


def labels(menus=None):
    if menus is None:
        fresh = {k for group in allocation().values() for k in group}
        need(len(fresh) == 1360 and not fresh.intersection(CAL), "training identities")
        return {
            u: tuple(sorted(fresh.union(CAL))) if u in TRAIN else tuple(sorted(CAL))
            for u in TRAIN + HELD
        }
    keys = set()
    for batch in menus:
        keys.update(batch)
    need(
        len(menus) == 136 and len(keys) == 544 and not keys.intersection(CAL),
        "score positions",
    )
    return {u: tuple(sorted(keys)) for u in HELD}


def load_table(raw, menus=None):
    return parse_rows(raw, labels(menus))


def parse_rows(raw, wanted):
    rows = csv.reader(io.StringIO(raw.decode("ascii"), newline=""))
    header = next(rows, None)
    need(header == old.HEADER, "header")
    seen = [header]
    result = {}
    for dut, settings in wanted.items():
        body = {}
        for t in settings:
            row = next(rows, None)
            need(
                row is not None
                and len(row) == 7
                and row[:4] == list(map(str, (dut, *t))),
                "missing, extra or out-of-order observation",
            )
            freq, current, status = row[4:]
            if status == "ok":
                f, i = old.value(freq), old.value(current)
                need(f is not None and f > 0 and i is not None, "invalid public sample")
                body[t] = (Fraction(f), Fraction(i))
            else:
                need(
                    status in ("absent", "invalid", "flagged")
                    and not freq
                    and not current,
                    "masked response",
                )
                body[t] = None
            seen.append(row)
        result[dut] = body
    need(
        next(rows, None) is None and encode(seen) == raw,
        "extra row or alternate representation",
    )
    return result


def devices(fit):
    need(set(fit) == set(TRAIN + HELD), "split")
    donors = tuple(u for u in TRAIN if old.complete(fit[u]))
    need(len(donors) >= 3, "fewer than three complete donors")
    for u in HELD:
        need(
            set(fit[u]) == set(CAL) and old.complete(fit[u]),
            "incomplete held calibration",
        )
    return donors


def targets_ok(fit, outcomes):
    need(set(outcomes) == set(HELD), "test roster")
    for u in HELD:
        need(
            old.complete(outcomes[u]) and old.signs(fit[u]) == old.signs(outcomes[u]),
            "incomplete or inconsistent held response",
        )


def acquire(menus=None):
    """Rehash each public file before selecting the permitted response fields."""
    from external.darus.source import fetch

    old.check_files()
    files = json.loads((ARCHIVE / "data/files.json").read_bytes())
    rows = [old.HEADER]
    for dut, selection in labels(menus).items():
        path, proof = fetch(dut)
        spec = files[path.name]
        need(
            all(proof[t] == spec[t] for t in ("md5", "sha256", "size")),
            "source revision",
        )
        n, answers = old.sample(path, selection)
        need(
            n == spec["grid_rows"] == 680000 and set(answers) == set(selection),
            "file extent",
        )
        subset = [(dut, *k, *answers[k]) for k in selection]
        checked = encode([old.HEADER, *subset])
        parse_rows(checked, {dut: selection})
        # A later failure must preserve already validated numerical extracts.
        dest = EXPORT / "partial" / ("fit" if menus is None else "test")
        dest.mkdir(parents=True, exist_ok=True)
        saved = dest / f"dut-{dut:02d}.csv"
        if not saved.exists():
            with saved.open("xb") as f:
                f.write(checked)
        need(saved.read_bytes() == checked, "different partial record")
        rows.extend(subset)
        print(
            "Roster",
            dut,
            proof["sha256"],
            n,
            "Requested",
            len(selection),
            "usable",
            sum(x[2] == "ok" for x in answers.values()),
            flush=True,
        )
    raw = encode(rows)
    load_table(raw, menus)
    return raw


def export(raw, menus=None):
    """Only validated attributed numerical tables are eligible for export."""
    load_table(raw, menus)
    name = "fit.csv" if menus is None else "test.csv"
    EXPORT.mkdir(exist_ok=True, parents=True)
    with (EXPORT / name).open("xb") as f:
        f.write(raw)
    print(CREDIT)
    print("SHORTLIST-BEGIN", name, len(raw), digest(raw))
    for i, line in enumerate(raw.decode("ascii").splitlines()):
        print("SHORTLIST-ROW", i, line)
    print("SHORTLIST-END", name, len(raw), digest(raw), flush=True)
