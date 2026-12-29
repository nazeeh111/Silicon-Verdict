"""Bind each reported endpoint to its routed circuit and evaluate frozen choices."""

import argparse
import csv
import io
import json
import tempfile
import zipfile
import zlib
from contextlib import contextmanager
from itertools import product
from pathlib import Path

from asic.carryspan import timing
from manufacturing.records import digest, formatted, require

from ...bypass import direction_audit as audit
from ...bypass.design import write
from . import capture, delivery, evaluate, forecast, inventory, stage
from .run import TIMING_DIGEST, TIMING_RUN, TIMING_SOURCE

HERE = stage.HERE / "analysis"
INPUTS = HERE / "replies.zip"
PROVENANCE = HERE / "source.json"
KEYS = tuple(product(stage.MODES, forecast.CORNERS))
DIRECTIONS = ("rise", "fall")
SLOT_FIELDS = (
    "layout",
    "corner",
    "carry",
    "lane",
    "bit",
    "initial",
    "arrival_s",
    "required_s",
    "slack_s",
    "period_fs",
    "path_sha256",
)


@contextmanager
def restore(root=None):
    if root is not None:
        yield root
        return
    index = json.loads(PROVENANCE.read_bytes())
    raw = INPUTS.read_bytes()
    require(
        index["revision"] == TIMING_SOURCE
        and index["run"] == TIMING_RUN
        and digest(raw) == index["sha256"] == TIMING_DIGEST
        and index["physical"] is index["approved"] is False
        and index["decision"] == "HOLD",
        "timing provenance",
    )
    with (
        tempfile.TemporaryDirectory(prefix="sv-paths-") as tmp,
        zipfile.ZipFile(io.BytesIO(raw)) as z,
    ):
        folder = Path(tmp).resolve()
        allowed = {
            f"ui/f-endpoints/{mode}-{corner}.{ext}"
            for mode, corner in KEYS
            for ext in ("xz", "json")
        }
        require(
            len(allowed) == len(z.namelist()) and set(z.namelist()) == allowed,
            "timing archive paths",
        )
        for item in z.infolist():
            require(
                0 < item.file_size <= 8_000_000 and item.compress_type in (0, 8),
                "report member size",
            )
            write(folder, {Path(item.filename).name: z.read(item)})
        yield folder


def direction(doc, suite):
    main, split = {}, {}
    for c, launch in enumerate(DIRECTIONS):
        for lane in (0, 1):
            base = f"lane_{lane}_{launch}"
            main.update(audit.parse(suite[base + ".json"], doc, c, lane, None))
            for initial, edge in enumerate(DIRECTIONS):
                split.update(
                    audit.parse(suite[f"{base}_{edge}.json"], doc, c, lane, initial)
                )
    audit.verify(main, split)
    return main, split


def check_views(doc, views, *, direct_bypass=None):
    require(set(views) == set(capture.VIEWS), "timing views")
    registers = doc["registers"]
    common = timing.check_base(views["base", 0], registers, 0, width=64)
    zero = views["arithmetic", 0]
    control, slots = direction(doc, zero)
    path_set = timing.directed(
        {k: zero[k] for k in capture.PLAIN},
        registers,
        "arithmetic",
        direct_bypass=direct_bypass,
    )
    for (c, lane, b, e), score in control.items():
        item = path_set[DIRECTIONS[c]][lane * 32 + b]
        require(
            score.period == item["period_fs"] and int(item["end_direction"]) == e,
            "unsplit polarity",
        )
    # Identical raw reports need to be parsed only once. A changed report
    # must pass the full register, path, sign and timing tests on its own.
    changes = {}
    # decode() interns byte-identical files. Group all reports by the
    # actual byte strings, including two non-primary settings that agree.
    checked = {}
    for mask in range(1, 16):
        view = views["arithmetic", mask]
        if view == zero:
            continue
        key = tuple(view[name] for name in sorted(view))
        if key not in checked:
            _, parsed = direction(doc, view)
            timing.directed(
                {k: view[k] for k in capture.PLAIN},
                registers,
                "arithmetic",
                direct_bypass=direct_bypass,
            )
            checked[key] = parsed
        other = checked[key]
        changes[str(mask)] = {
            "unavailable": sorted(set(slots) - set(other)),
            "new": sorted(set(other) - set(slots)),
            "different_paths": sorted(
                k for k in slots.keys() & other.keys() if slots[k].path != other[k].path
            ),
            "different_periods": sorted(
                k
                for k in slots.keys() & other.keys()
                if slots[k].period != other[k].period
            ),
            "different_bytes": sorted(k for k in zero if view[k] != zero[k]),
        }
    taps = {k: v[64:] for k, v in path_set.items()}
    bypass = []
    for mask in range(4):
        values = timing.directed(
            views["bypass", mask], registers, "bypass", direct_bypass=direct_bypass
        )
        row = {}
        for c, sign in enumerate(DIRECTIONS):
            entries = values[sign]
            require(entries[64:] == taps[sign], "tap control change")
            contrary = [
                i
                for i, r in enumerate(entries[:64])
                if int(r["end_direction"]) != (c ^ ((mask >> (i // 32)) & 1))
            ]
            row[sign] = {
                "contrary": contrary,
                "peak_fs": [
                    max(x["period_fs"] for x in entries[n : n + 32]) for n in (0, 32)
                ],
            }
        bypass.append(row)
    return slots, {
        "unrestricted": common,
        "taps_fs": {k: [x["period_fs"] for x in rows] for k, rows in taps.items()},
        "signed_slots": len(slots),
        "missing": sorted(evaluate.PINS - set(slots)),
        "mask_changes": changes,
        "bypass": bypass,
    }


def compute(folder):
    inventory.verify()
    details = {}
    grid = {}
    table = io.StringIO()
    writer = csv.writer(table, lineterminator="\n")
    writer.writerow(SLOT_FIELDS)
    for mode in stage.MODES:
        doc = delivery.package(mode)[0]
        for corner in forecast.CORNERS:
            views = capture.read(mode, corner, doc, folder)
            slots, checks = check_views(doc, views)
            key = mode + "-" + corner
            checks["reports"] = digest((folder / (key + ".json")).read_bytes())
            checks["bytes"] = digest((folder / (key + ".xz")).read_bytes())
            details[key] = checks
            grid[mode, corner] = {k: r.period for k, r in slots.items()}
            for k, score in sorted(slots.items()):
                writer.writerow([mode, corner, *k, *score])
            print(
                key,
                len(slots),
                "signed slots,",
                len(checks["mask_changes"]),
                "different filesets",
                flush=True,
            )
    raw = table.getvalue().encode("ascii")
    n = sum(len(scores) for scores in grid.values())
    stable = all(
        not (
            item["different_periods"]
            or item["different_paths"]
            or item["unavailable"]
            or item["new"]
        )
        for row in details.values()
        for item in row["mask_changes"].values()
    )
    summary = {
        "schema": "sv-f-timing-view-audit-1",
        "decision": "HOLD",
        "physical": False,
        "approved": False,
        "evidence": "extracted_static_timing",
        "index": digest(inventory.LOCK.read_bytes()),
        "endpoint_csv": digest(raw),
        "signed_count": n,
        "no_selector_effect": stable,
        "views": details,
    }
    result = {"views.json": formatted(summary), "slots.csv.z": zlib.compress(raw, 9)}
    if all(set(row) == evaluate.PINS for row in grid.values()) and len(grid) == 18:
        score, classes = evaluate.analyze(grid)
        score["timing_summary"] = digest(result["views.json"])
        score["hypotheses"]["no_selector_effect"] = stable
        result.update({"results.json": formatted(score), "classes.csv": classes})
        evaluate.show(score)
    else:
        print("Incomplete timing panel. Full comparison unresolved.")
    return result


def verify(result, output):
    for name, raw in result.items():
        held = (output / name).read_bytes()
        if name.endswith(".z"):
            data = zlib.decompressobj()
            expected = zlib.decompress(raw)
            require(
                data.decompress(held, len(expected) + 1) == expected
                and data.eof
                and not data.unused_data,
                "changed slot archive",
            )
        else:
            require(held == raw, "different " + name)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--reports",
        type=Path,
        help="fresh raw OpenSTA capture in place of the downloaded archive",
    )
    cli.add_argument(
        "--out",
        type=Path,
        help="store results in this new folder, otherwise check the published rows",
    )
    args = cli.parse_args()
    with restore(args.reports) as output:
        result = compute(output)
    if args.out:
        write(args.out, result)
    verify(result, args.out or HERE)
