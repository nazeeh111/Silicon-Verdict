"""Authenticate the two incomplete jobs without admitting either as a trial."""

import argparse
import json

from benchmark.product import io
from manufacturing.records import digest, formatted, tree

from ..program import need
from . import evidence, place, rig
from . import frame as F

HISTORICAL = "2ebfe7f5e2f34666d8b9143403f9cb83e8eb1ff2"
PINS = {
    "a": {
        "run": "51972363105",
        "commit": "e8d307fa5d648ebb89cbb1c3678ed08556be0e5e",
        "manifest_sha256": "70cd665593471e1922d1a8209390b22b55a1b4cbab5055b069bb6ce7fe724554",
    },
    "b": {
        "run": "51972415584",
        "commit": "fc63c409654cac788bd07fd099d6b6d8cd4e7131",
        "manifest_sha256": "0713053fd4c7e6333d33e649f9e5d47094eac1af3c3cac13a2c619e32699cec5",
    },
}
ORIGINAL = {
    "place.py": "1416d1dcc01f34a045aa84c5f0527b6db8a495312a125010cf2c3f8b6d0f21b0",
    "place.sh": "bf384fc96582e262231bbfc4522184777b1bfaab1659fc0075e2b8aad290dce4",
}


def read(phase, book, fetch=False):
    pin = PINS[phase]
    files = tree(pin["commit"], fetch)
    raw = files.pop("manifest.json")
    files.pop("README.md")
    meta = json.loads(raw)
    need(
        meta["conclusion"] == "failure"
        and meta["run_attempt"] == 1
        and meta["head_sha"] == HISTORICAL
        and meta["path"] == ".github/workflows/reproduce.yml"
        and meta["artifacts"][0]["name"]
        == "audit-" + rig.stage(phase) + "-" + HISTORICAL
        and meta["html_url"]
        == "https://github.com/nazeeh111/Silicon-Verdict/actions/runs/" + pin["run"]
        and digest(raw) == pin["manifest_sha256"]
        and raw == formatted(meta)
        and meta["files"] == {k: digest(b) for k, b in files.items()},
        "foreign failed job",
    )
    j = next(iter(F.jobs(phase)))
    need(
        set(files) == {rig.PREFIX + t + ".json" for t in ("tools", j)}
        and json.loads(files[rig.PREFIX + "tools.json"]) == evidence.toolchain(phase),
        "interrupted payload",
    )
    prior = book["screen"][j]
    stamp, body = io.decode(phase, j, files[rig.PREFIX + j + ".json"])
    need(
        stamp == {"input": prior["source"], "error": None}
        and json.loads(body["producer.json"])
        == {**place.producer(), "source": ORIGINAL},
        "incomplete run source",
    )
    for side in ("left", "right"):
        place.verify_side(body, side)
    row = rig.inspect(phase, j, body)
    evidence.routed_entry(row, prior)
    print(
        "Failed run",
        pin["run"],
        "retained one circuit",
        j,
        "two orientations. Excluded from scoring.",
        flush=True,
    )
    return j, row


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    book = place.frozen()
    for key in PINS:
        read(key, book, args.fetch)
