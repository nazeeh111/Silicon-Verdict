"""Replay both endpoint polarities from archived OpenSTA bytes, with the old query unchanged."""

import argparse
import csv
import io
import json
import zipfile
import zlib
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from asic.carryspan import timing
from characterization.exercise.polarity import SENSE
from manufacturing.records import digest, formatted, require

from . import design, population, review
from . import directional as d

ARCHIVE = "1cdc202318fdac640868cc84b248c4c50cacdc9d16dea13f0e1538855ac66a85"
TOOL = {
    "sha256": "431e76eb5e9c87421d04ba53f2a5f6c8c362a91f19fdcabed8bbb7ba61acb8b9",
    "version": "3.2.0",
}
RUN = "52162469363"
SOURCE = "a88bb2b1e31d2f549c8406b850a34fd084bffed6"
SLOTS = [
    (c, l, b, e)
    for c in range(2)
    for l in range(2)
    for b in range(32)
    for e in range(2)
]
FIELDS = (
    "layout",
    "corner",
    "mask",
    "carry",
    "lane",
    "bit",
    "initial",
    "arrival_s",
    "required_s",
    "slack_s",
    "period_fs",
    "path_transitions_sha256",
)


class Score(NamedTuple):
    arrival: str
    required: str
    slack: str
    period: int
    path: str


def parse(raw, doc, c, l, e):
    """An absent path is different from an empty or malformed file."""
    census = doc["registers"]
    require(c in (0, 1) and l in (0, 1) and e in (None, 0, 1), "report group")
    result = {}
    launch = census["source"] + "/Q"
    chain = [x + "/X" for x in census["ordered_cells"]]
    # The data fork leaves at 112. Calibration continues through cell 140.
    require(len(chain) == 140 and census["tap_indices"][-1] == 140, "delay-line length")
    chain = chain[:112]
    common = chain + [census["fork"] + "/X", "arithmetic_gate/X"]
    for j, (source, fs, r) in timing.rows(raw, census).items():
        require(32 * l <= j < 32 * (l + 1) and source == 96, "wrong lane or launch")
        path = r["source_path"]
        pins = [p["pin"] for p in path]
        marks = [int(SENSE[p["sv_transition"]]) for p in path]
        take = [
            i
            for i, pin in enumerate(pins)
            if pin.startswith("delay_")
            and pin.endswith("/X")
            or pin in ("arithmetic_gate/X", "bypass_gate/X", census["fork"] + "/X")
        ]
        require(
            r["source_clock"] == r["target_clock"] == "clk"
            and r["source_clock_edge"] == r["target_clock_edge"] == "rise"
            and pins[0] == r["startpoint"] == launch
            and pins[-1] == r["endpoint"] == census["state"][j] + "/D"
            and r["data_arrival_time"] == path[-1]["arrival"],
            "misidentified register, time or clock",
        )
        require(
            [pins[i] for i in take] == common
            and all(marks[i] == c for i in [0, *take]),
            "changed launch, shared stages or gate",
        )
        require(e is None or marks[-1] == e, "wrong end direction")
        a, b, s = (str(r[k]) for k in ["data_arrival_time", "required_time", "slack"])
        require(
            0 < fs < review.PERIOD and fs == review.reconstruct(a, b, s),
            "duration mismatch",
        )
        result[c, l, j % 32, marks[-1]] = Score(
            a, b, s, fs, digest(formatted(list(zip(pins, marks, strict=True))))
        )
    return result


def load(mode, corner, root=None):
    if root is not None:
        return d.read(root, mode, corner)
    raw = (d.HOME / "replies.zip").read_bytes()
    require(digest(raw) == ARCHIVE, "unrecognized run artifact")
    prefix = "end-directions/"
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        expected = {
            prefix + x for m in d.LAYOUTS for t in d.CORNERS for x in d.names(m, t)
        }
        require(
            len(z.namelist()) == len(expected) and set(z.namelist()) == expected,
            "archive inventory",
        )
        receipt, name = d.names(mode, corner)
        blob = z.read(prefix + name)
        source = z.read(prefix + receipt)
        reports = json.loads(source)["reports"]
        require(
            source
            == formatted(
                d.manifest(review.delivered(mode), corner, TOOL, reports, blob)
            ),
            "different workflow inputs",
        )
        return TOOL, d.decode(reports, blob)


@lru_cache(maxsize=1)
def original():
    data = (review.HOME / "timing/endpoints.csv.z").read_bytes()
    require(digest(zlib.decompress(data)) == population.TABLE, "old table")
    rows = review.read(data)
    baseline = {}
    for m, t, query, launch, lane, bit, initial, a, b, s, period in rows:
        if query == "arithmetic-0":
            k = (d.SIGNS.index(launch), lane, bit, initial)
            baseline.setdefault((m, t), {})[k] = (a, b, s, period)
    require(
        len(baseline) == 12 and all(len(v) == 128 for v in baseline.values()),
        "old endpoints",
    )
    return baseline


def verify(control, split, reference=None):
    require(
        len(control) == 128 and len({k[:3] for k in control}) == 128, "missing control"
    )
    require(set(control) <= set(split) <= set(SLOTS), "control slot unavailable")
    if reference is not None:
        require(
            {k: v[:4] for k, v in control.items()} == reference,
            "original control did not replay",
        )
    for k, x in control.items():
        other = split.get((*k[:3], 1 - k[3]))
        require(split[k][:4] == x[:4], "held direction time changed")
        require(other is None or x.period >= other.period, "larger opposing score")
    return len(split)


def audit(mode, corner, root=None):
    doc = d.package(mode)[0]
    tool, suites = load(mode, corner, root)
    tables = []
    repeats = {}
    differences = Counter()
    for mask in d.MASKS:
        suite = suites[mask]
        control, split = {}, {}
        if not mask or suite != suites[0]:
            plain = {
                f: v
                for f, v in suite.items()
                if f.startswith("taps_") or f.count("_") == 2
            }
            timing.directed(plain, doc["registers"], "arithmetic")
        for c, carry in enumerate(d.SIGNS):
            for lane in range(2):
                for e in (None, 0, 1):
                    suffix = "" if e is None else "_" + d.SIGNS[e]
                    raw = suite[f"lane_{lane}_{carry}{suffix}.json"]
                    key = (c, lane, e, raw)
                    if key not in repeats:
                        repeats[key] = parse(raw, doc, c, lane, e)
                    (control if e is None else split).update(repeats[key])
        verify(control, split, original()[mode, corner] if not mask else None)
        if mask:
            for k in SLOTS:
                base, alt = tables[0].get(k), split.get(k)
                differences["availability"] += int((base is None) != (alt is None))
                if base and alt:
                    differences["period"] += int(base.period != alt.period)
                    differences["path"] += int(base.path != alt.path)
            differences["report_bytes"] += sum(suite[k] != suites[0][k] for k in suite)
        tables.append(split)
    return tool, tables, dict(differences)


def report(root=None):
    counts = {}
    rows = io.StringIO(newline="")
    table = csv.writer(rows, lineterminator="\n")
    table.writerow(FIELDS)
    previous = None
    for mode in d.LAYOUTS:
        for corner in d.CORNERS:
            tool, suites, mask_effect = audit(mode, corner, root)
            require(previous is None or tool == previous, "mixed timing engines")
            previous = tool
            print(mode, corner, [len(g) for g in suites], mask_effect, flush=True)
            counts[mode + "/" + corner] = {
                "present": [len(g) for g in suites],
                "mask_changes": mask_effect,
            }
            for mask, sl in enumerate(suites):
                for k in SLOTS:
                    table.writerow([mode, corner, mask, *k, *sl.get(k, [""] * 5)])
    raw = rows.getvalue().encode("ascii")
    return {
        "schema": "sv-end-directions-1",
        "run": RUN,
        "revision": SOURCE,
        "zip_sha256": ARCHIVE,
        "plan": d.PIN,
        "old_endpoints": population.TABLE,
        "tool": previous,
        "rows_sha256": digest(raw),
        "slots": 12288,
        "views": counts,
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }, raw


def check(root=None, record=False):
    require(root is None or not record, "can only register the pinned public run")
    meta, raw = report(root)
    if record:
        design.write(
            d.HOME,
            {"review.json": formatted(meta), "slots.csv.z": zlib.compress(raw, 9)},
        )
    saved = json.loads((d.HOME / "review.json").read_bytes())
    if root is not None:
        # Different host builds may reproduce the table. Keep the original provenance.
        require(meta["tool"]["version"] == saved["tool"]["version"], "tool version")
        meta["tool"] = saved["tool"]
    require(
        meta == saved and raw == zlib.decompress((d.HOME / "slots.csv.z").read_bytes()),
        "saved review mismatch",
    )
    print(
        "All 1,536 old controls and their scores reproduced. No silicon evidence. HOLD."
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--reports", type=Path)
    mode.add_argument("--record", action="store_true")
    args = cli.parse_args()
    check(args.reports, args.record)
