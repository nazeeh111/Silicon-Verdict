"""Read the 110 selected, paired layouts without assigning outcomes to the rest."""

import argparse
import json
import zlib
from datetime import datetime

from ...fir.evidence import routed_entry
from ...program import canonical, need, sha
from .. import evidence as old
from .. import route
from . import archive, place
from . import population as P

SOURCE = "7945a0682bf85b7b93d71d247660d30b403ee741"
PINS = [
    [
        "52050364723",
        "369ce27476fcd6959b1656b5c71f2abe28f9476f",
        "a26769e659c4cc12fef085576c1b868667c0cc7b907876d762ea979116043310",
    ],
    [
        "52051139777",
        "a04d25275c9d76884e64c8fdeb1cef7df32c7416",
        "5a4f19c40bf131738f8f8007e4c33145e28f1a8fe7a22ab195c9053c884d77db",
    ],
    [
        "52050398978",
        "8dcacbd31f974497f4216cd3a582718ef78fd5af",
        "5e06f4cbaccdde6e1fe856d9b0b24c13f139abc7f7f61f369a64be87414b5fb3",
    ],
]
FROZEN = "2026-12-27T03:14:19Z"
COMMITTED = "2026-12-27T03:23:57Z"


def read(*, fetch=False, capture=False, raw=False):
    forecast, screen = place.load()
    queue = place.partition(forecast)
    need(
        datetime.fromisoformat(FROZEN) < datetime.fromisoformat(COMMITTED),
        "forecast order",
    )
    for tag in P.PARTS:
        record = json.loads(
            zlib.decompress((archive.DEST / (tag + ".json.z")).read_bytes())
        )
        updated = record["receipt"]["manifest"]["updated_at"]
        need(
            datetime.fromisoformat(updated) < datetime.fromisoformat(FROZEN), "late map"
        )
    by_source = {r["source"]: r for r in screen.values()}
    need(len(by_source) == len(screen) == 480, "source substitution")

    def inspect(files, i, v, text):
        return route.inspect(files, i, v, text, by_source[sha(text.encode())])

    rows = {}
    for phase, pin in zip(place.GROUPS, PINS, strict=True):
        spec = {
            "after": COMMITTED,
            "stage": "process-remainder-" + phase,
            "pin": pin,
            "queue": queue[phase],
            "revision": SOURCE,
            "tools": place.identity(phase, old.prior_tools(phase)),
        }
        records = archive.use(
            spec, capture=capture, raw=raw, fetch=fetch, inspect=inspect
        )
        for key, r in records.items():
            need(key not in rows, "duplicate observation")
            routed_entry(r, screen[key])
            rows[key] = r
        if raw or capture or fetch:
            print(
                "Verified",
                phase,
                len(records),
                "sources",
                sha(canonical(records)),
                flush=True,
            )
    return forecast, screen, rows


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--capture", action="store_true", help=argparse.SUPPRESS)
    pred, before, after = read(**vars(cli.parse_args()))
    print("Required", pred["required"], "measured on silicon", False)
    print(
        "Mapped",
        len(before),
        "routed",
        len(after),
        "flagged",
        [k for k, v in after.items() if v["issues"]],
    )
    print(sha(canonical(after)))
