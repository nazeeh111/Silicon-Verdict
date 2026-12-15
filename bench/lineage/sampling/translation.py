"""Check phase-invariant replay from decimal CSV timestamps, including large epochs."""

import argparse
import json
import tempfile
from collections import Counter
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

from bench.trace import pair
from manufacturing.records import digest, formatted, require

from . import traces
from .bounds import PS, Reader

OFFSETS = ("1000.2", "8796093021208.00475", "8796093022208", "-8796093022208.003")
OUT = traces.screen.ROOT / "translations.json"
HASH = "c5d2760d6fff7a1f336ab43f3c09921b4d8aec9da48cea2bd326b726e8553e11"
EXAMPLE = "34d0b3536e11dfab5d7984ee5863edaeedb1351a69ed86b827ca550401a7a8e2"


def translate(buf, offset, delta="0"):
    """Apply a common shift, optionally advance the whole tail for failure controls."""
    rows = buf.decode("ascii").splitlines()
    z = Decimal(offset)
    step = Decimal(delta)
    changes = [rows[0]]
    for row in rows[1:]:
        t, _, values = row.partition(",")
        t = Decimal(t)
        changes.append(f"{t + z + (step if t >= 1000 else 0)},{values}")
    return ("\n".join(changes) + "\n").encode("ascii")


def observed(path, buf, cal, requested):
    path.write_bytes(buf)
    try:
        result = pair(path, cal, requested)
        return [result.lower_ps, result.upper_ps]
    except ValueError as exc:
        if str(exc) != "period outside qualified envelope":
            raise
        return None


def run():
    data = traces.OUTPUT.read_bytes()
    require(digest(data) == traces.HASH, "different reader inputs")
    summary = {}
    comparisons = []
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "pulse.csv"
        for z in OFFSETS:
            counts = Counter()
            chain = sha256()
            for item in json.loads(data)["cases"]:
                request = item["period_twice_fs"] / PS
                r = Reader(item["rate_msa"], *item["widths"])
                cal = traces.settings(r, item["radius_twice_fs"])
                for sample in item["samples"]:
                    original = traces.samples(r, sample["k"])
                    require(
                        digest(original) == sample["sample_sha256"],
                        "different starting trace",
                    )
                    shifted = translate(original, z)
                    before = observed(path, original, cal, request)
                    after = observed(path, shifted, cal, request)
                    require(
                        before == after
                        and (after is not None) == sample["decision"].endswith("_pass"),
                        "translation affected classification",
                    )
                    counts[sample["decision"]] += 1
                    chain.update(
                        formatted([sample["sample_sha256"], digest(shifted), after])
                    )
            require(dict(counts) == json.loads(data)["results"], "missing samples")
            summary[z] = {"counts": dict(counts), "receipt": chain.hexdigest()}
            print(z, dict(counts), flush=True)
        r = Reader(250000, 2, 2)
        raw = traces.samples(r, 270)
        require(digest(raw) == EXAMPLE, "different equality example")
        for z in ("0", *OFFSETS):
            for delta in ("0", "-0.0001"):
                for radius in (34000, 34001):
                    received = observed(
                        path, translate(raw, z, delta), traces.settings(r, radius), 1086
                    )
                    require(
                        (received is None) == (delta != "0" and radius == 34000),
                        "outside timing qualification",
                    )
                    if received:
                        require(
                            Decimal.from_float(received[0]) <= 1069 + Decimal(delta)
                            and Decimal.from_float(received[1])
                            >= 1091 + Decimal(delta),
                            "uncertainty rounded inward",
                        )
                    comparisons.append(
                        {
                            "origin_shift_ps": z,
                            "tail_shift_ps": delta,
                            "radius_half_fs": radius,
                            "returned_ps": received,
                        }
                    )
    return {
        "decision": "HOLD",
        "approved": False,
        "physical": False,
        "evidence": "translated_clock_fixtures",
        "examples": comparisons,
        "reader_sha256": digest(
            (traces.screen.ROOT.parents[1] / "trace.py").read_bytes()
        ),
        "source": EXAMPLE,
        "cases": summary,
    }


def replay(write=False):
    body = formatted(run())
    if write:
        with OUT.open("xb") as f:
            f.write(body)
    require(
        (write or digest(body) == HASH) and OUT.read_bytes() == body,
        "translation outcome",
    )
    print(digest(body), "HOLD")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    replay(**vars(parser.parse_args()))
