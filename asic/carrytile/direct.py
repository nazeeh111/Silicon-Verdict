"""Rebuild all matched-input gate results and validate the two typical examples."""

import argparse
import gzip
import json
from collections import Counter

from asic.carryjoint.trials import put
from asic.recurrence import archives
from manufacturing.records import digest, formatted, require

from . import audit, pin_archive, probe_check

JOB = "feedback-tile-ports"
HERE = audit.ROOT / "direct"
PINS = {
    "carrytile": {
        "run": "50680173702",
        "commit": "2e9041658e04e40c3dc86adbdfd3eb757bbabddd",
        "source": "0b562cfcb6a0ad14117d62997e37b897a81d4e9a",
        "manifest_sha256": "2f4eb0b15a02d54b0795272289594ca27d97821a220bbaa730045f477a950e2f",
        "count": 2,
        "size": 92277,
    },
    "carryrace": {
        "run": "50680180818",
        "commit": "5ff9232000ee4739ec37144323de77cb4eed277d",
        "source": "0b562cfcb6a0ad14117d62997e37b897a81d4e9a",
        "manifest_sha256": "62573352d0d916ad8ba400073b94d069c5482251f5fca5cb19bf9938fae48df6",
        "count": 2,
        "size": 94270,
    },
    "carrybase": {
        "run": "50680586904",
        "commit": "d573b7eb03cf98cfac79d545af649f60278b23e2",
        "source": "d45aa15a51e4dc84ab3ccc310bf2fedc2396920d",
        "manifest_sha256": "8e87c52dc4c85235ed09d5e8bd38a23a1e67eaedccbed473b80f90cf5338a0d1",
        "count": 2,
        "size": 95680,
    },
}


def load(pair, *, capture=False, raw=False, fetch=False):
    root = HERE / pair
    record = root / "manifest.json"
    pin = PINS[pair]
    if capture:
        receipt, files = archives.seal(pin["run"], pin["commit"], JOB)
    else:
        receipt = json.loads(record.read_bytes())
        files = archives.raw(receipt, JOB, fetch) if raw or fetch else {}
    manifest = archives.check(receipt, JOB)
    require(
        receipt["pin"] == {k: pin[k] for k in ("run", "commit", "manifest_sha256")}
        and digest(formatted(manifest)) == pin["manifest_sha256"]
        and manifest["head_sha"] == pin["source"]
        and pin["count"] == 2
        and set(manifest["files"])
        == {audit.PREFIX + m + "-ports.json" for m in audit.PAIRS[pair]},
        "port archive identity",
    )
    put(record, formatted(receipt), capture)
    results = {}
    for m in audit.PAIRS[pair]:
        key = audit.PREFIX + m + "-ports.json"
        f = root / (m + "-ports.json.gz")
        if capture and not f.exists():
            put(f, gzip.compress(files[key], compresslevel=9, mtime=0), True)
        payload = gzip.decompress(f.read_bytes())
        require(
            digest(payload) == manifest["files"][key]
            and (not files or payload == files[key]),
            "observed port bytes",
        )
        doc = json.loads(payload)
        require(payload == formatted(doc), "unexpected encoding")
        results[m] = doc
    return results


def examples(summaries):
    """Check which reported period wins after the directly observed pin test."""
    model = json.loads(
        gzip.decompress((audit.ROOT / "common-input.json.gz").read_bytes())
    )
    rows = model["results"]["carrytile"]["tt"]["strict"]["classes"]
    by_class = {tuple(v[:2]): v for v in rows}
    rows = []
    for m, off in (("carrytile", 0), ("carryfliptile", 1)):
        seen = set()
        for family, k, observed in summaries[m]["examples"]:
            require((family, k) not in seen, "duplicate example")
            seen.add((family, k))
            compare = by_class[1, k]
            match = False
            gap = None
            if "default" in observed and "neural" in observed:
                gap = observed["default"][0] - observed["neural"][0]
                match = (
                    gap == compare[4 + off]
                    and [observed[u][1] for u in ("default", "neural")]
                    == compare[8][2 * off : 2 * off + 2]
                )
            rows.append([m, family, k, gap, match])
        require(seen == {(a, k) for a in range(3) for k in (31, 32)}, "missing example")
    return rows


def run(capture=False, raw=False, fetch=False):
    totals = Counter()
    summaries = {}
    require(set(PINS) == set(audit.PAIRS), "incomplete study")
    for pair in audit.PAIRS:
        support = pin_archive.read(pair)
        for mode, record in load(pair, capture=capture, raw=raw, fetch=fetch).items():
            summary = probe_check.validate(mode, record, support)
            s = summary["totals"]
            require(
                (s["read_bytes"], s["controls"], s["paired_paths"])
                == (792 * 19, 396, 66 * 3 * 3 * 64)
                and s["control_bits"] == 396 * len(record["names"]),
                "incomplete observation",
            )
            totals.update(s)
            summaries[mode] = summary
            print(
                mode,
                "ports",
                summary["pins"],
                "differences",
                len(summary["differences"]),
                flush=True,
            )
    cases = examples(summaries)
    out = {
        "schema": "sv-tile-direct-summary-1",
        "approved": False,
        "physical": False,
        "decision": "HOLD",
        "totals": dict(totals),
        "examples": cases,
        "reports": summaries,
    }
    put(HERE / "results.json", formatted(out), capture)
    print(dict(totals), flush=True)
    print("Matched common-input examples", sum(o[-1] for o in cases), "of", len(cases))
    return out


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--capture", action="store_true", help=argparse.SUPPRESS)
    mode.add_argument("--raw", action="store_true")
    mode.add_argument("--fetch", action="store_true")
    run(**vars(cli.parse_args()))
