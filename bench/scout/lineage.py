"""Verify that changing one bound controller digest explains the entire fixture delta.

Construct historical hashes in memory. Never emit a replacement record. Accept
only the artificial companion fixture with its known revision pair.
"""

from pathlib import Path

from ..model import digest, dumps, loads, require, sha

ORIGINAL = "97f2c0a546c30d4c399a4144e60e9c13603a411f381583d2d51f1c74acd65102"
UPDATED = "9b557b1fe8b6ca93ea36144d04db67dcb3724fac37389118ea746a90cee7c606"
LOCK = "66e643f0703f82cc34278c28f3a554ebcbed2d368c3886573199b7d5a4494b47"
INDEX = Path(__file__).with_name("fixtures.json")


def line(value):
    return (dumps(value) + "\n").encode()


def history(folder, current):
    require(sha(INDEX) == LOCK, "original fixture changed")
    older = loads(INDEX.read_bytes())
    require(
        current["evidence"] == older["evidence"] == "scout_fixture"
        and current["physical_observations"] == older["physical_observations"] == 0,
        "fixture evidence only",
    )
    count = 0
    for a, b in zip(current["rows"], older["rows"], strict=True):
        name = b["name"]
        require(
            a["name"] == name and name in ("early", "late", "center", "mixed"),
            "scenario",
        )
        base = folder / name
        payload = (base / "parent.json").read_bytes()
        parent = loads(payload)
        require(
            parent["evidence"] == "scout_fixture"
            and parent["code"]["bench/model.py"] == UPDATED,
            "unexpected controller",
        )
        parent["code"]["bench/model.py"] = ORIGINAL
        previous = digest(line(parent))
        path = base / "result.json"
        require(sha(path) == a["replay_sha256"], "new replay")
        result = loads(path.read_bytes())
        changed = dict(a)
        for stage, key in (("pilot", "pilot_sha256"), ("score", "scoring_sha256")):
            stream = (base / (stage + ".jsonl")).read_bytes()
            header, events = stream.split(b"\n", 1)
            description = loads(header)
            record = result[stage]
            require(
                digest(stream) == a[key] == record["raw_sha256"]
                and events.count(b"\n") == record["events"] == a[stage + "_events"],
                "new stream",
            )
            for section in (description, record):
                require(
                    section["evidence"] == "scout_fixture"
                    and section["freeze_sha256"] == digest(payload),
                    "fictional plan",
                )
                section["freeze_sha256"] = previous
                if stage == "score":
                    section["pilot_sha256"] = result["pilot"]["raw_sha256"]
                    section["pilot_replay_sha256"] = digest(
                        dumps(result["pilot"]).encode()
                    )
            # Copy every observed byte including the event order unchanged.
            record["raw_sha256"] = changed[key] = digest(line(description) + events)
            count += record["events"]
        changed["replay_sha256"] = digest(line(result))
        require(changed == b, "different events or decisions for " + name)
    require(count == 624, "fixture event count")
    return count


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    print(
        history(args.folder, loads((args.folder / "index.json").read_bytes())),
        "synthetic events match the original",
    )
