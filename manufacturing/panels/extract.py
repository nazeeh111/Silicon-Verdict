"""Measure sensitivity to polygon purpose, preserving the three raw networks."""

import argparse
import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from decimal import Context, Decimal, Inexact, localcontext
from pathlib import Path
from typing import ClassVar

from asic.recurrence import archives
from manufacturing import dsp_pex
from manufacturing.extraction import full, macro, probe
from manufacturing.records import REV, digest, formatted, require

from . import diagnostic, pairing, repair, scans
from .bounds import BASE, DELAYED, GDS, GEOMETRIES, SINGLE, package

STAGE = "dsp-extract"
PREFIX = "audit/pex/dsp/reports/"
PROTOCOL = "7f42cd11ae6ba6585de8d5da1e98021ccaa90d370cd04e2a4e5fa358b0bc1930"
PINS = {
    "manual-carrytile": "37950b6a5b09320f623610dbe77d6ff6a26d8a0e2cc5b01d63fe33d95072d868",
    "manual-carryfliptile": "3f7010608e57d38dedf6c7af28e4c3de77e1d8f42ce4f7143c10140f31193ce6",
    "manual-carryrace": "0e0be1d157e522ed768857478f05bbe9d242b6bc4fc26015acb534839b710c7e",
    "manual-carryfliprace": "d696b638be43fde34b5db7f710eea7a9e80c5e73f1476689d56784b97ed4720f",
    "manual-carrybase": "7295aa700dbaf3f4921a57dab52069894de4802a941f8a9592a01295aac410bb",
    "manual-carryflipbase": "1cdb602e8c4e0d9f8465b1a785f728c72f50c66b5428fb6efc67257fa660ce4d",
    "strict-carrytile": "1abc8bf9ce73ce9acac5c13c2ec02d9f956a7f9034889d5d4a2a1b661564910b",
    "strict-carryfliptile": "8997461d72cd15c196faef96f1997e71c486a135de19e99b8948ec39d49679cb",
    "strict-carryrace": "2e0ce01a6ced433d060e771f22cbf65bc1707ca51934e03b264998f44456123a",
    "strict-carryfliprace": "c1e66a06b934a9da21ba9922b4d0faecdb120ef83833ce23a5325a874e91397a",
    "strict-carrybase": "3267458c7be7f0f009c058ae0389458ce29aee90e76be650b49c2b2125f06155",
    "strict-carryflipbase": "99568ec1709c4cf2554433fd3acedc731e0e80e69d433ea642cec341674fd6ef",
    "strict-carryjoint": "5a8dc8a447d12092ef9cdc7eed1dc279f403273c483c5589dd31ad93a57adb49",
    "strict-carryflipjoint": "8c946218bbee7b0147aa867f1825bb02d7100fc7c1b26f7e8f5c1badf7bfdf5e",
    "strict-carryjoint60": "74ee56bd1466dd105d12672800c83901e53958e5d9728ac4f56f8010def243ea",
    "strict-carryflipjoint60": "da66783837160435a29778899d051aa2011bc6397a503744ab8b084308e2a157",
    "carryjoint60": "758babb612995527e42786891c1317a19f36d09987f197fae28a3a1867046171",
    "carryflipjoint60": "482e6de95561063b67a165bd557d7070a6a506084fcd4252ffaf1735d822f616",
    "carryjoint": "ddfe4c0be02b96b7bdb8018d421fd8fe1640547991d816db38f82580f80dde25",
    "carryflipjoint": "58ac702d0856ab05127494456f14a82eb8c970dd45309dc848ccf5162cb5ca94",
    "carryspan": "bc9f99b22b393ae3e86fa27375643b5dfb298d94536c12a49901770bbead58de",
    "carryflipspan": "6f8c83f1ea2cc1ad80acd65f397908339bbdeb6b64dba3edc360bc644dec6319",
    "carryspace": "fd0666dbdbc2a06ae3d0be5163e3f04d893072b34de65b2d895385a44c974f79",
    "carryflipspace": "9567a4a0b011d0d1aed138d95b6a984d892507de4eecaa485d615497b22b2ca7",
    "edge-four": "a453e0a79ce8f5cd5a9dd2a158f8f3c089a4c701c2e12a3fe08fea7ebce33a43",
    "fine-exchange4": "1a9cbb5561a1fb3460c7c7a32b0d68da2aa4256b2dab8b1e6ec706f9ed78d832",
    "fine-four": "0ccc165ceb42526d6551a0eeb419c9187d2df4346942ac7342c49ad67d4e1f6b",
    "exchange4": "33ef342b1e5f5c4dafb39f2ebe03860fbc8013922b1fb740e51874cf5cb9cc88",
    "four": "95d428420755434a8ed546f949d570cf6784e8e32bf6f1983fd769ca4f379f6e",
    "swapped": "aa2693422206fda2a9f81fed8fd5e7427c82fa5d639e8ab970552e8cf4fac592",
    "mixed": "7e90c1e701c9ba3e6b5fef21c021939956aa50af725c8fe1763aca647d5161c3",
    "mask": "1085379e709a445352ea2dc3e9469ec6c73e8b27b9f9b03138c0513d236f0303",
    "exchange": "ee396474352508169b1ac372fc602c81dbb791684e6ed3fb54531014f4e0a2d9",
    "base": "1f1ddbc4e840c2b26a39bb555526f332d993c08fe14697e256d9f0bb035f6106",
}
SCALE = {"": 15, "m": 12, "u": 9, "n": 6, "p": 3, "f": 0, "a": -3}


def femto(token):
    found = full.NUMBER.fullmatch(token)
    require(found, "unrecognized SPICE value")
    # scaleb obeys the caller's context. Preserve every input digit before
    # comparing bins, even when two values differ only after digit 28.
    value = Decimal(found[1])
    with localcontext(Context(prec=len(value.as_tuple().digits))) as context:
        context.traps[Inexact] = True
        return value.scaleb(SCALE[token[found.end(1) :].lower()])


def numeric(values):
    bins = Counter()
    for token, n in values.items():
        require(type(n) is int and n > 0, "count")
        bins[femto(token)] += n
    return bins


def total_ff(counts):
    """Sum signed fF with room for every digit, multiplicity and carry."""
    if not counts:
        return Decimal(0)
    # Use a common decimal position for the least significant input digit.
    # No partial sum can exceed the largest magnitude times the total count.
    low = min(0, min(k.as_tuple().exponent for k in counts))
    high = max(0, max(k.adjusted() for k in counts))
    digits = high - low + 1 + len(str(sum(counts.values())))
    with localcontext(Context(prec=digits)) as context:
        context.traps[Inexact] = True
        return sum((n * k for k, n in counts.items()), Decimal(0))


def quantify(observed):
    bins = {key: numeric(raw[1]) for key, raw in observed.items()}
    base = bins["bare"]
    return {
        key: {
            "floating_comments": sum(
                n
                for row, n in observed[key][0].items()
                if row.endswith(" ; **FLOATING")
            ),
            "sum_fF": format(total_ff(counts), "f"),
            "nonzero": sum(counts.values()) - counts[0],
            "distinct_values": len(counts),
            "equal": base == counts,
            "removed": sum((base - counts).values()),
            "added": sum((counts - base).values()),
            "common": sum((base & counts).values()),
        }
        for key, counts in bins.items()
    }


REFINED = tuple("fine-" + name for name in SINGLE)


class Strict:
    """Use the same three controls on an explicitly identified later geometry."""

    PINS: ClassVar[dict[str, str]] = {
        m: (scans.REFLECTED[m] if m.endswith("60") else scans.PINS[m])[
            "manifest_sha256"
        ]
        for m in scans.PINS
    }

    @staticmethod
    def verify(mode, fetch=False):
        return scans.inspect(mode, fetch, reflected=mode.endswith("60"))


STRICT = tuple("strict-" + m for m in Strict.PINS if m not in scans.TILE_RUNS)
TILE_STRICT = tuple("strict-" + m for m in scans.TILE_RUNS)
TILE_MANUAL = tuple("manual-" + m for m in scans.TILE_RUNS)


def stage(mode):
    """Resolve the geometrical experiment independently of the original design."""
    if mode in TILE_MANUAL:
        design = mode.removeprefix("manual-")
        if design == "carrybase":
            return design, BASE / design, diagnostic
        if design == "carryflipbase":
            return design, pairing.ROOT / design, pairing
        require(design in repair.TILE_REPAIR, "missing manual search")
        return design, repair.ROOT / design, repair
    if mode in STRICT + TILE_STRICT:
        design = mode.removeprefix("strict-")
        folder = scans.ROOT / "reflections" if design.endswith("60") else scans.ROOT
        return design, folder / design, Strict
    if mode == "edge-four":
        return "four", pairing.ROOT / "four", pairing
    if mode in REFINED:
        design = mode.removeprefix("fine-")
        return design, repair.ROOT / design, repair
    require(mode in GEOMETRIES + DELAYED, "unknown copy")
    return mode, BASE / mode, diagnostic


def reconstruct(mode, fetch=False):
    design, root, group = stage(mode)
    filled = group.verify(design, fetch)
    bare = package(design)[0][GDS]
    report = json.loads((root / "density.json").read_bytes())["copy"]
    return macro.controls(report, bare, filled)


def metadata(mode):
    design, _, group = stage(mode)
    require(
        digest((BASE / "extraction.md").read_bytes()) == PROTOCOL, "extraction plan"
    )
    return {
        "schema": "sv-registered-pex-1",
        "design": mode,
        "diagnostic_manifest": group.PINS[design],
        "method": PROTOCOL,
        "script": digest((probe.HERE / "probe.tcl").read_bytes()),
        "pdk": REV,
        "extractor": probe.MAGIC,
        "technology": probe.PINS,
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "evidence": "diagnostic_extraction",
    }


def run(mode, pdk, fetch):
    streams = reconstruct(mode, fetch)
    out = dsp_pex.TARGET / "reports"
    rc = probe.setup(pdk)
    out.mkdir(exist_ok=False, parents=True)
    with ThreadPoolExecutor(max_workers=2) as executor:
        result = list(
            executor.map(lambda item: dsp_pex.extract(*item, rc, out), streams.items())
        )
    values = {name: caps for name, row, caps in result}
    doc = {
        **metadata(mode),
        "records": {name: row for name, row, caps in result},
        "spelling": dsp_pex.scores(values),
        "numeric": quantify(values),
    }
    (out / "response.json").write_bytes(formatted(doc))
    print(doc["numeric"])


def read_text(blob, r):
    """Recount from the retained text, preserving multiplicities and signs."""
    text = dsp_pex.unpack(json.loads(blob))
    require(r["text_sha256"] == digest(text.encode()), "network text")
    ids = set()
    rows = []
    for line in text.splitlines():
        cols = line.split()
        if not cols or cols[0][0].upper() != "C":
            continue
        ident = cols[0]
        require(
            re.fullmatch(r"C[0-9]+", ident)
            and ident not in ids
            and len(cols) >= 4
            and cols[4:] in ([], [";", "**FLOATING"]),
            "incomplete, extra or duplicated capacitor",
        )
        ids.add(ident)
        rows.append(" ".join(cols[1:]))
    return full.verify(formatted(sorted(rows)), r)


def verify(mode, raw=False, fetch=False, admit=False):
    design, folder, group = stage(mode)
    data, record = archives.read(STAGE, ["response.json"], prefix=PREFIX, root=folder)
    h = digest((folder / (STAGE + ".json")).read_bytes())
    require(
        h == PINS.get(mode) or (admit and raw and mode not in PINS), "receipt drift"
    )
    doc = data["response.json"]
    kinds = set(full.VARIANTS)
    require(
        {k: v for k, v in doc.items() if k not in ("records", "spelling", "numeric")}
        == metadata(mode)
        and set(doc["records"]) == set(doc["numeric"]) == kinds
        and set(doc["spelling"]) == kinds - {"bare"}
        and record["manifest"]["files"].keys()
        == {PREFIX + k + ".json" for k in kinds | {"response"}},
        "method or report inventory changed",
    )
    if raw or fetch:
        files = archives.raw(record, STAGE, fetch)
        designs = reconstruct(mode, fetch)
        streams = {k: digest(v) for k, v in designs.items()}
    else:
        copy = json.loads((folder / "density.json").read_bytes())["copy"]
        manifest = json.loads((folder / "manifest.json").read_bytes())
        require(
            digest((folder / "manifest.json").read_bytes()) == group.PINS[design]
            and manifest["files"]["audit/density.json"]
            == digest((folder / "density.json").read_bytes()),
            "diagnostic mismatch",
        )
        streams = {"bare": copy["original"], "filler": copy["diagnostic"]}
    require(
        len({r["gds"] for r in doc["records"].values()}) == 3
        and all(doc["records"][k]["gds"] == v for k, v in streams.items()),
        "wrong geometry",
    )
    observed = {}
    n0 = doc["records"]["bare"]["capacitors"]
    for k, r in doc["records"].items():
        n = r["capacitors"]
        t = doc["numeric"][k]
        require(
            n == r["elements"]["C"] == sum(r["signs"].values())
            and n > 0
            and n - r["signs"].get("zero", 0) == t["nonzero"]
            and Decimal(t["sum_fF"]).is_finite(),
            "invalid capacitor inventory",
        )

        def tally(q, count=n):
            return (
                q["common"] + q["added"] == count
                and q["common"] + q["removed"] == n0
                and min(q["added"], q["removed"], q["common"]) >= 0
            )

        require(
            tally(t) and t["equal"] is (t["added"] == t["removed"] == 0),
            "numerical difference",
        )
        if k != "bare":
            spell = doc["spelling"][k]
            require(
                set(spell) == {"terms", "values"}
                and all(
                    tally(q) and q["same"] is (q["added"] == q["removed"] == 0)
                    for q in spell.values()
                )
                and spell["terms"]["common"]
                <= spell["values"]["common"]
                <= t["common"],
                "string difference",
            )
        if raw or fetch:
            observed[k] = read_text(files[PREFIX + k + ".json"], r)
    if raw or fetch:
        require(
            doc["spelling"] == dsp_pex.scores(observed)
            and doc["numeric"] == quantify(observed),
            "reconstructed comparison changed",
        )
    print("PEX", mode, h, doc["numeric"])
    return doc


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "mode", choices=GEOMETRIES + DELAYED + REFINED + STRICT + TILE_STRICT + TILE_MANUAL + ("edge-four",)
    )
    cli.add_argument("--pdk", type=Path)
    cli.add_argument("--admit", action="store_true")
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    a = cli.parse_args()
    if a.pdk:
        require(not a.admit and not a.raw, "use a fresh implementation context")
        run(a.mode, a.pdk.resolve(), a.fetch)
    else:
        verify(a.mode, a.raw or a.fetch, a.fetch, a.admit)
