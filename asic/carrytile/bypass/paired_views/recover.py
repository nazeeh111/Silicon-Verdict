"""Recover the exact comparison receipt from earlier, unmodified timing reports.

No STA execution here. The expected digest came from the separate Linux run
that timed the newly named netlists. Arithmetic reports include all masks.
"""

import argparse
import json
import subprocess
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from asic.carryspan import timing
from manufacturing.records import REPOSITORY, TOP, digest, formatted, require

from .. import direction_audit as archive
from .. import directional as d
from ..pair.replay import SLOTS, TOPS
from .gates import IDENTITY, timed_files

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
EXPECTED = "86fc025b84ed3f3a8e03004c5563cf8b1c85497a1e612d836148c500fe4e91cc"
BASE = (
    (
        "9328216c6ce0f26191be4718a60b48df5e63a791",
        "a53e8be1753bd70c300f359d493cffff94ba0d7df75afb2212fb1ced99cb1c48",
    ),
    (
        "aab9653e4e25e1507b2595b47b1a892ef23e55bd",
        "b4a33c6133b494a2c22ce5ed6d6f4d45f95a155794fdde4ce0b212ca82d2aaea",
    ),
)
REPORT = HERE / "timing.json"


@contextmanager
def access(fetch):
    if not fetch:
        yield ROOT
        return
    with TemporaryDirectory() as scratch:
        subprocess.run(["git", "init", "--bare", "-q", scratch], check=True)
        subprocess.run(
            [
                "git",
                "-C",
                scratch,
                "fetch",
                "--no-tags",
                "--depth=1",
                REPOSITORY + ".git",
                *(q[0] for q in BASE),
            ],
            check=True,
            timeout=420,
        )
        yield Path(scratch)


def original(repo, slot, corner):
    commit, pin = BASE[slot]

    def read(name):
        return subprocess.check_output(
            ["git", "-C", repo, "show", commit + ":" + name], timeout=120
        )

    identity = read("manifest.json")
    require(digest(identity) == pin, "base manifest changed")
    name = "audit/carryline-reports/" + SLOTS[slot] + "-" + corner + "-raw.json"
    raw = read(name)
    require(
        digest(raw) == json.loads(identity)["files"][name], "different path reports"
    )
    return {
        f: timing.unpack(v)
        for f, v in json.loads(raw)["views"]["base-0"]["reports"].items()
    }


def replacement(raw, top):
    # This reader reasons from the old structured objects. Only after
    # proving the occurrences exhaustive do we substitute in the bytes.
    require(top in TOPS, "unexpected top")
    old = TOP.encode()
    rows = json.loads(raw)["checks"]
    require(
        len(rows) > 0 and raw.count(old) == 2 * len(rows) and top.encode() not in raw,
        "top name count",
    )
    for row in rows:
        for key in ("source_clock_path", "target_clock_path"):
            node = row[key][0]
            require(
                node["instance"] == "" and node["cell"] == TOP and node["pin"] == "clk",
                "old root clock cell",
            )
    return raw.replace(old, top.encode())


def exercise(repo, slot, corner):
    top, mode = TOPS[slot], SLOTS[slot]
    doc = timed_files(slot)[0]
    raw = original(repo, slot, corner)
    stats = timing.check_base(raw, doc["registers"], 0, width=64)
    named = {
        key: replacement(v, top) if key.endswith(".json") else v
        for key, v in raw.items()
    }
    tool, masks = archive.load(mode, corner)
    require(
        tool == archive.TOOL and set(masks) == set(range(4)), "wrong indexed replies"
    )
    archive.audit(mode, corner)
    table = {}
    changed = {}
    seen = {}
    for i, case in masks.items():
        readings = {}
        require(set(case) == d.expected(), "missing mask reports")
        for key, value in case.items():
            h = digest(value)
            if h not in seen:
                seen[h] = digest(replacement(value, top))
            readings[key] = seen[h]
        table[str(i)] = digest(formatted(readings))
        changed[str(i)] = sorted(case)
    return {
        "mode": mode,
        "corner": corner,
        "top": top,
        "library": d.lib_hash(corner),
        "slots": 1024,
        "base": stats,
        "unrestricted_original": {k: digest(v) for k, v in raw.items()},
        "unrestricted": {k: digest(v) for k, v in named.items()},
        "unrestricted_serialization_changes": sorted(
            k for k in raw if raw[k] != named[k]
        ),
        "arithmetic_serialization_changes": changed,
        "reports": table,
    }


def recover(repo):
    rows = []
    for slot in (0, 1):
        for corner in ("ff", "tt", "ss"):
            row = exercise(repo, slot, corner)
            rows.append(row)
            print(
                row["top"],
                corner,
                row["base"]["setup_slack_fs"],
                row["base"]["hold_slack_fs"],
                flush=True,
            )
    data = formatted(
        {
            "schema": "sv-e-top-replay-2",
            "tool": archive.TOOL,
            "parent_tool": archive.TOOL,
            "parent_archive": archive.ARCHIVE,
            "identity": IDENTITY,
            "decision": "HOLD",
            "fabrication_approval": False,
            "integrated": False,
            "measurements": 0,
            "rows": rows,
            "changed_report_serializations": 360,
        }
    )
    require(digest(data) == EXPECTED, "different timing receipt " + digest(data))
    return data


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    p.add_argument(
        "--record",
        action="store_true",
        help="restore the original CI receipt only on exact digest match",
    )
    opts = p.parse_args()
    with access(opts.fetch) as repo:
        raw = recover(repo)
    if opts.record:
        with REPORT.open("xb") as out:
            out.write(raw)
    require(REPORT.read_bytes() == raw, "record mismatch")
    print("Recovered the independent Linux timing digest", digest(raw), "HOLD.")


if __name__ == "__main__":
    main()
