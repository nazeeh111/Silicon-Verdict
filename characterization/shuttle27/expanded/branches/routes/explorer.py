"""Render the standalone planner, or independently replay a JSON download."""

import argparse
import json
from pathlib import Path

from manufacturing.records import digest, formatted, require

from ... import layout
from .. import menu, place
from . import archive, prepare, simulate
from . import independent as check
from . import policies as p
from .refresh import transfer

HERE = p.HERE
VIEW = HERE / "view"
DISPLAY = HERE.parents[4] / "docs/fallback/index.html"
KEYS = ("fixed", "ready", "previous", "preferred", "three", "any")


def study():
    raw = p.OUTPUT.read_bytes()
    require(
        digest(raw) == prepare.CERT
        and digest((place.ROOT / "snapshot.json").read_bytes()) == place.SNAPSHOT,
        "changed drawing or selection",
    )
    return json.loads(raw)


def dataset():
    doc = study()
    info, board = transfer.inputs()
    ready = menu.checked()
    require(
        digest((HERE / "assemblies.json").read_bytes()) == simulate.PIN
        and digest(archive.SUMMARY.read_bytes())
        == "5bd341bbf986ddc2c40ab191cbc58be3c16e391e0f765643644eb4f50d41dcb7"
        and tuple(ready["preferred"]) == p.ADDRESSES
        and all(y >= 18 for _, y in board),
        "layout change",
    )
    current = json.loads(place.OUTPUT.read_bytes())
    chosen = doc["optimum"]
    guarantees = {
        "fixed": 0,
        "ready": ready["guaranteed_losses"],
        "previous": current["previous_branches"]["blocking_count"] - 1,
        "preferred": current["maximin"]["blocking_count"] - 1,
        "three": chosen["guarantee"],
        "any": current["movable_minimum_loss"] - 1,
    }
    options = {
        "grid": {
            "rows": [
                "".join("F" if (i, j) in board else "-" for i in range(20))
                for j in range(28)
            ],
            "inactive": sorted(layout.INACTIVE),
        },
        "map": info,
        "certificate": prepare.CERT,
        "routes": chosen["routes"],
        "previous": current["previous_branches"]["left"],
        "guarantees": guarantees,
        "ready": [ready["preferred"], *ready["disjoint"]],
        "scenarios": {k: row["lost"] for k, row in doc["examples"].items()},
        "eligible": doc["census"][-1]["by_guarantee"]["14"],
        "total": doc["census"][-1]["total"],
        "trial_inputs": {k: list(codes) for k, codes in prepare.CASES.items()},
        "earlier": [ready["preferred"], list(place.OLD)],
    }
    price = info["calculation"]
    require(
        price["tiles_eur"] + price["devkits_eur"] + price["worldwide_economy_eur"]
        == price["displayed_eur"]
        and info["decision"] == "HOLD"
        and not info["approved"]
        and not info["physical"],
        "cost or scope",
    )
    return options


def export():
    html = (VIEW / "app.html").read_text()
    body = json.dumps(dataset(), sort_keys=True, separators=(",", ":"))
    core = (
        (HERE.parents[1] / "view/logic.js").read_text()
        + "\n"
        + (VIEW / "solve.js").read_text()
    )
    require("<" not in body, "JSON contains markup")
    for tag, value in (
        ("DATA", body),
        ("CSS", (VIEW / "style.css").read_text()),
        ("LOGIC", core),
        ("PAGE", (VIEW / "app.js").read_text()),
    ):
        marker = "@@" + tag + "@@"
        require(
            html.count(marker) == 1 and "</script" not in value.lower(),
            "template " + tag,
        )
        html = html.replace(marker, value.strip())
    return html.encode()


def expected(key, lost, map_digest=transfer.CSV):
    require(
        key in KEYS
        and type(lost) is list
        and all(type(x) is int for x in lost)
        and sorted(set(lost)) == lost,
        "unsorted or invalid selectors",
    )
    free, small, large, _ = check.geometry()
    require(map_digest in (check.CSV, transfer.CSV), "unknown drawing")
    if map_digest == transfer.CSV:
        free = set(transfer.physical().values())
    marked = set(lost)
    require(marked <= free, "site outside free grid")
    doc = study()
    ready = menu.checked()
    rows = {}
    for name, branches in {
        "previous": (place.CURRENT,),
        "preferred": (p.BASE,),
        "three": tuple(map(tuple, doc["optimum"]["routes"])),
        "any": p.TUPLES,
    }.items():
        reply = check.remaining(small, large, marked, branches)
        pick = reply["choice"]
        rows[name] = {
            "panels": reply["panels"],
            "branches": reply["assignments_left"],
            "addresses": pick["addresses"] if pick else None,
            "sites": pick["sites"] if pick else [],
        }
    for name, alternatives in (
        ("fixed", [ready["preferred"]]),
        ("ready", [ready["preferred"], *ready["disjoint"]]),
    ):
        matches = []
        for codes in alternatives:
            area = set(large[codes[-2]])
            for a in codes[:6:2]:
                area.update(small[a // 32][a])
            if not area & marked:
                price = sum(check.price(i, z) for i, z in enumerate(codes[::2]))
                matches.append((price, codes, sorted(area)))
        _, chosen, sites = min(matches, default=(0, None, []))
        rows[name] = {
            "panels": len(matches),
            "branches": int(bool(matches)),
            "addresses": chosen,
            "sites": sites,
        }
    return {
        **place.HOLD,
        "schema": "sv-branch-export-1",
        "map": map_digest,
        "certificate": prepare.CERT,
        "selected": key,
        "lost": lost,
        "policies": rows,
    }


def object_fields(values):
    require(len(values) == len(dict(values)), "repeated JSON key")
    return dict(values)


def verify_bytes(raw):
    require(0 < len(raw) <= 65536, "input size")
    data = json.loads(raw, object_pairs_hook=object_fields)
    require(
        isinstance(data, dict) and set(data) >= {"selected", "lost"},
        "missing policy or list",
    )
    result = expected(data["selected"], data["lost"], data.get("map"))
    require(
        formatted(data) == formatted(result), "export differs from coordinate replay"
    )
    return data["policies"][data["selected"]]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    option = cli.add_mutually_exclusive_group()
    option.add_argument("--write", action="store_true")
    option.add_argument("--verify", type=Path)
    args = cli.parse_args()
    if args.verify:
        with args.verify.open("rb") as fp:
            print(verify_bytes(fp.read(65537)), "HOLD")
    else:
        page = export()
        if args.write:
            DISPLAY.parent.mkdir(parents=True, exist_ok=True)
            DISPLAY.write_bytes(page)
        require(page == DISPLAY.read_bytes(), "stale site planner")
        print(len(page), digest(page), "HOLD")
