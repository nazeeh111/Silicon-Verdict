"""Validate the three disjoint pre-placement batches of the registered extension."""

import argparse

from ...fir.evidence import map_entry
from ...program import canonical, need, sha
from .. import evidence as E
from .. import synthesis as lab
from . import archive
from . import map as producer
from . import population as P

REVISION = "ac37331815ee54be24ef8bc1b3b08e1f8626e515"
PINS = [
    [
        "52046188469",
        "e078dc5cb411f43e45c776bdbaad51a7763d5c66",
        "2bd974c22356d94988405ed2d7b986102aa12eea685cc98196801956bfcc152b",
    ],
    [
        "52046215777",
        "5e3cb313a7f318f0d2462b7be62ed2bba4a52393",
        "91299305d8475542467bc3c1bccdbb08dd4f03dd7270cbde6b42559d248ff901",
    ],
    [
        "52046230386",
        "008231677c327fd31b5de89141c910daf9164893",
        "ed0cf8eb276e1141ac340fc1b7f49898adac88e288041232d907e1e366ec76cf",
    ],
]


def spec(phase):
    return {
        "stage": "remainder-" + phase,
        "revision": REVISION,
        "pin": PINS[P.PARTS.index(phase)],
        "queue": P.mappings(phase),
        "tools": producer.identity(phase, E.prior_tools(phase)),
        "after": "2026-12-27T02:43:38Z",
    }


def read(*, raw=False, fetch=False, capture=False):
    rows = {}
    for phase in P.PARTS:
        group = archive.use(
            spec(phase), raw=raw, fetch=fetch, capture=capture, inspect=lab.inspect
        )
        need(
            len(group) == 160 and not rows.keys() & group.keys(),
            "repeated or incomplete batch",
        )
        for result in group.values():
            map_entry(result)
        rows.update(group)
    doc, _ = P.tasks()
    need({k: r["source"] for k, r in rows.items()} == doc["source"], "source coverage")
    return rows


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--raw", action="store_true", help="verify graphs and reports from each archive"
    )
    cli.add_argument(
        "--fetch", action="store_true", help="fetch the pinned raw Git objects first"
    )
    cli.add_argument("--capture", action="store_true", help=argparse.SUPPRESS)
    report = read(**vars(cli.parse_args()))
    print(
        "Verified",
        len(report),
        "sources for all 48 mapping tasks.",
        sha(canonical(report)),
    )
