"""Assemble the common probes and the original unfiltered reference inputs."""

import argparse
import json
from functools import lru_cache
from pathlib import Path

from ..model import digest, dumps, loads, require

HERE = Path(__file__).resolve().parent
FILE = HERE / "catalog.json"
KEY = "b54ccd528bdcfd47938444cfdbabeea0cd880de1f421184c637d058325258623"
LAYOUTS = ("four", "exchange4")
NAMES = ("direct", "signed", "binary", "skew")
ALIASES = ("w00061-3", "w00717-3", "w29261-3")


def identity(a, b, j):
    return f"w{a + 256 * b:05d}-{j}"


def generate():
    from asic.fourway import chains, score, support

    table = support.read()
    book = score.read()
    assignments = {
        key: {"gds": data["gds"], "netlist": data["net"]}
        for key, data in book["layouts"].items()
    }
    rows = {}
    for row in table["rows"]:
        a, j = row["a"], row["bit"]
        b, q, r = row["states"]
        tag = identity(a, b, j)
        require(tag not in rows, "duplicate trial")
        rows[tag] = {
            "a": a,
            "b": b,
            "q": q,
            "r": r,
            "bit": j,
            "group": "shared",
            "input_sha256": row["draw"],
        }
    for trial in chains.sampled():
        b, q, r = trial["states"]
        rows[trial["name"]] = {
            "a": trial["a"],
            "b": b,
            "q": q,
            "r": r,
            "bit": 1,
            "group": "directed" if trial["name"] == "target" else "reference",
            "input_sha256": digest(dumps(trial).encode()),
        }
    return (
        json.dumps(
            {
                "schema": "sv-four-cases-1",
                "layouts": assignments,
                "physical": False,
                "approved": False,
                "support": support.PIN,
                "vectors": rows,
            },
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode()


@lru_cache(maxsize=1)
def read():
    raw = FILE.read_bytes()
    require(digest(raw) == KEY, "changed vector population")
    catalog = loads(raw)
    require(
        catalog["physical"] is catalog["approved"] is False
        and set(catalog["layouts"]) == set(LAYOUTS),
        "scope",
    )
    tests = catalog["vectors"]
    require(
        len(tests) == 851
        and sum(v["group"] == "reference" for v in tests.values()) == 32
        and all(k in tests for k in (*ALIASES, "target")),
        "covered cases",
    )
    for tag, x in tests.items():
        a, b, q, r, j = (x[k] for k in ("a", "b", "q", "r", "bit"))
        require(
            q == (a * 21 + b * 25) % 256 and r == (a * 21 + q * 25) % 256, "behavior"
        )
        if x["group"] == "shared":
            require(
                tag == identity(a, b, j)
                and (q ^ b).bit_count() == 1
                and (r ^ q) & (1 << j),
                "switching rule",
            )
    return catalog


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    a = p.parse_args()
    content = generate()
    if a.record:
        require(KEY is None, "catalog already pinned")
        with FILE.open("xb") as f:
            f.write(content)
    require(content == FILE.read_bytes(), "changed stimulus")
    print(digest(content))
