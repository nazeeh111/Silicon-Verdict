"""Rebuild the held-out transfer estimates and audit their chronology."""

import argparse
import json
import subprocess
import zlib
from pathlib import Path

from manufacturing.records import digest, formatted, require

from . import batch, evidence, issue, outcome, preflight, seal

HERE = issue.HERE
TARGET = HERE / "routed.json.z"
SCORES = HERE / "scores.json"
SUMMARY = HERE / "targets.json"
ROUTES = "48c11656131a3499ddd1dd702b18fe5825d308cdccc33d449f0d991eaa80e44a"
REPORT = "a128bef4a21d2047bcf4e7478d8d9949524a2470d143edfa68408dce36aa706d"
PUBLISHED_AT = "2026-12-19T19:41:04Z"
CONFIRMATION = {
    "conclusion": "success",
    "created_at": "2026-12-19T19:38:27Z",
    "head_sha": "5bc33cb3ab3d7dfbac3082b8d3d81b4615dd9121",
    "html_url": "https://github.com/nazeeh111/Silicon-Verdict/actions/runs/50530887151",
    "id": 50530887151,
    "path": ".github/workflows/waveform-replay.yml",
    "run_attempt": 1,
    "updated_at": "2026-12-19T19:42:08Z",
}
ACTIVATED = "8fd4de7166370f9d2171f6cf76282d2fc21cc9cf"


def check_times(history, records, document):
    closed = max(row["basis"]["finish"] for row in history.values())
    require(
        closed < PUBLISHED_AT < CONFIRMATION["updated_at"]
        and CONFIRMATION["conclusion"] == "success"
        and CONFIRMATION["run_attempt"] == 1,
        "forecast chronology",
    )
    require(
        not {v["basis"]["run"] for v in history.values()}.intersection(
            {v["basis"]["run"] for v in records.values()}
        ),
        "run reused",
    )
    require(
        all(v["basis"]["start"] > CONFIRMATION["updated_at"] for v in records.values()),
        "premature evaluation",
    )
    require(
        document["roster"] == issue.LOCK
        and seal.LOCK == batch.FORECAST
        and digest(formatted(history)) == document["prescreen"],
        "uncommitted decision",
    )


def lineage(records):
    count = preflight.same_recipe(preflight.ticket(records))
    published = preflight.git("show", "-s", "--format=%ct", batch.PUBLISHED)
    import datetime

    stamp = datetime.datetime.fromtimestamp(int(published), datetime.timezone.utc)
    require(
        stamp.isoformat().replace("+00:00", "Z") == PUBLISHED_AT, "timestamp mismatch"
    )
    for earlier, later in (
        (CONFIRMATION["head_sha"], batch.PUBLISHED),
        (batch.PUBLISHED, ACTIVATED),
    ):
        preflight.git("merge-base", "--is-ancestor", earlier, later)
    for head in sorted({d["basis"]["head"] for d in records.values()}):
        preflight.git("merge-base", "--is-ancestor", ACTIVATED, head)
        for name, sha in (
            ("predictions.json", batch.FORECAST),
            ("roster.json", issue.LOCK),
        ):
            require(
                digest(
                    subprocess.check_output(
                        ["git", "show", head + ":benchmark/trace/" + name]
                    )
                )
                == sha,
                "different forecast on a worker",
            )
    return count


def assess(history, frozen, records):
    board = issue.read()
    seal.validate(records, board, True)
    check_times(history, records, frozen)
    data = outcome.outcomes(board, history, frozen, records)
    data["prediction"] = batch.FORECAST
    data["observations"] = digest(formatted(records))
    data["timeline"] = {
        "source": batch.PUBLISHED,
        "published": PUBLISHED_AT,
        "replay": CONFIRMATION,
        "activation": ACTIVATED,
        "first_test": min(v["basis"]["start"] for v in records.values()),
        "last_test": max(v["basis"]["finish"] for v in records.values()),
    }
    data["engineering"] = {k: evidence.stats(v) for k, v in records.items()}
    return data


def from_archive(fetch):
    idx = json.loads(SUMMARY.read_bytes())
    board = issue.read()["tasks"]
    require(
        set(idx) == {k for k, v in board.items() if v["population"] != "prior"},
        "unknown set",
    )
    rows = {}
    for key, pin in sorted(idx.items()):
        b = pin["basis"]
        item = evidence.inventory(key, "evaluate", (b["run"], b["git"]), fetch)
        require(preflight.ticket({key: item})[key] == pin, "mismatched route " + key)
        rows[key] = item
        print(key, b["run"], evidence.stats(item), flush=True)
    print(lineage(rows), "distinct execution heads")
    return rows


def read(raw=False, fetch=False):
    history, plan = seal.read()
    require(ROUTES and REPORT, "results unavailable")
    body = seal.document(TARGET)
    require(
        digest(body) == ROUTES and digest(SCORES.read_bytes()) == REPORT,
        "unrecognized data",
    )
    records = json.loads(body)
    require(
        formatted(records) == body
        and formatted(preflight.ticket(records)) == SUMMARY.read_bytes(),
        "target index drift",
    )
    if raw or fetch:
        require(from_archive(fetch) == records, "archive replay differs")
    data = assess(history, plan, records)
    require(formatted(data) == SCORES.read_bytes(), "different scores")
    return records, data


def snapshot(directory):
    require(
        ROUTES is None
        and REPORT is None
        and not any(p.exists() for p in (TARGET, SCORES)),
        "closed target",
    )
    history, plan = seal.read()
    rows = seal.collect(directory, issue.read(), True)
    lineage(rows)
    data = assess(history, plan, rows)
    packed = formatted(rows)
    require(
        SUMMARY.read_bytes() == formatted(preflight.ticket(rows)),
        "different target inventory",
    )
    for path, content in (
        (TARGET, zlib.compress(packed, 9)),
        (SCORES, formatted(data)),
    ):
        with path.open("xb") as f:
            f.write(content)
    require(seal.document(TARGET) == packed, "compression")
    print("ROUTES", digest(packed), "REPORT", digest(formatted(data)))
    return rows, data


def notice(rows, report):
    s = report["arms"]["reference"]
    e = report["engineering"]
    n = sum(t["layouts"] for t in e.values())
    ok = sum(t["ok"] for t in e.values())
    require(len(rows) == 24 and n == 522, "wrong routing count")
    print(
        "::notice title=Held-out transfer::",
        report["observations"],
        digest(formatted(report)),
        n,
        ok,
        "clean layouts, complete reference",
        s["complete"],
        "change",
        s["all"]["mean_change"],
        flush=True,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--capture", type=Path)
    a = cli.parse_args()
    records, data = snapshot(a.capture) if a.capture else read(a.raw, a.fetch)
    notice(records, data)
