"""Verify post-freeze chronology and recover both pin assignments from raw data."""

import argparse
from datetime import datetime

from ..fir import evidence as prior
from ..program import need, sha
from . import evidence as E
from . import frame as F
from . import route

SOURCE = "d1498b89119f705f129d2e39bc104a574948a95e"
FROZEN_AT = datetime.fromisoformat("2026-12-27T01:22:02+00:00")
START = datetime.fromisoformat("2026-12-27T01:28:44+00:00")
PINS = [
    [
        "52038230324",
        "a596110f00e84fcd9475f567ec47a7dd8e6894a9",
        "eec003f7e786b87691230925702b9d94520f7e344479c12c81c41367155548b0",
    ],
    [
        "52038243048",
        "f5476642352c0513e13a22d72160ee9e9864316e",
        "c36e5e260de71fb2c174bb467f793f19af2e8e404c091b52aa05712c29954814",
    ],
    [
        "52038253938",
        "80ff0ad1590e30d84180f00237aa610efe878108",
        "390e2e7fd2baae4f51308c5b5ea6cf7a77d910d002930590816d8716047a8dfb",
    ],
    [
        "52038265261",
        "a8e7f4dd18ee2b965cabe4a4511f5e631cee8352",
        "3658bdca8d2607132a5ed9b6215b69398f238deba3aa87be6159f69947b57484",
    ],
]


def check(phase, doc, screen):
    pin = PINS[F.PLACE.index(phase)]
    tools = route.identity(phase, E.prior_tools(phase))
    rows = E.read_rows(phase, pin, SOURCE, tools, doc)
    meta = doc["receipt"]["manifest"]
    need(
        datetime.fromisoformat(meta["created_at"]) > START > FROZEN_AT
        and all(
            datetime.fromisoformat(E.load(k)["receipt"]["manifest"]["updated_at"])
            < FROZEN_AT
            for k in F.MAP
        ),
        "placement before the prediction or late map",
    )
    for j, r in rows.items():
        prior.routed_entry(r, screen[j])
    return rows


def read(screen):
    rows = {}
    for phase in F.PLACE:
        group = check(phase, E.load(phase), screen)
        need(not rows.keys() & group.keys(), "batch overlap")
        rows.update(group)
    need(rows.keys() == screen.keys(), "incomplete routed evidence")
    return rows


def raw(phase, screen, fetch, record):
    pin = PINS[F.PLACE.index(phase)]
    expected = route.identity(phase, E.prior_tools(phase))
    doc, entries = E.raw(phase, pin, SOURCE, expected, fetch)
    rows = check(phase, doc, screen)
    if record:
        E.store(phase, doc)
    need(doc == E.load(phase), "different summary")

    def inspect(files, i, v, code):
        tag = sha(code.encode())
        (before,) = [screen[j] for j in rows if screen[j]["source"] == tag]
        return route.inspect(files, i, v, code, before)

    E.recheck(phase, entries, rows, inspect)
    print("Rechecked", phase, len(rows), "complete raw sets", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--part", choices=F.PLACE)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    args = cli.parse_args()
    maps, _ = route.inputs()
    if args.raw or args.fetch or args.record:
        for batch in (args.part,) if args.part else F.PLACE:
            raw(batch, maps, args.fetch, args.record)
    else:
        routed = read(maps)
        print(
            len(routed),
            "sources",
            sum(bool(r["issues"]) for r in routed.values()),
            "flagged. HOLD.",
        )
