"""Verify the six one-tile assignments and their three timing archives."""

import argparse
import gzip
import json
from decimal import Decimal

from asic.carryjoint.trials import PREFIX, put
from asic.carryspan import timing
from asic.offset.logic import MAP
from asic.offset.proof import LIB
from asic.recurrence import archives
from characterization.library import verify
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

from . import delivery, logic, stage
from .analysis import PAIRS

ROOT = delivery.RECORDS
PINS = {
    "logic": {
        "run": "50654833709",
        "commit": "26735677a8259b5b447bf59f16d0b993b3274d78",
        "source": "ff55e14fc36697c93db5ec434fa181150ce59ff7",
        "manifest_sha256": "fa7807cb53ce762f20adbefe04ffe73e4518636afa4e3707bd9ff1051db4d2ef",
    },
    "carrytile": {
        "run": "50657555656",
        "commit": "0b9b7a71110549a05c5f382e122bb825b60fef76",
        "source": "fa7cfc638d03f01ec5ee2a27959d2318057e18ff",
        "manifest_sha256": "3ea1430ded28e2f4fca79d500beda73dd9d20cbdcf8c40938518925f97315d44",
    },
    "carryrace": {
        "run": "50657560973",
        "commit": "bf3377929c34131c08c671877e1b73b002b5c06e",
        "source": "fa7cfc638d03f01ec5ee2a27959d2318057e18ff",
        "manifest_sha256": "9369ee3fdd0d41d528e74dfc312a30f26e96a13e6428fe092352b9cc69381d57",
    },
    "carrybase": {
        "run": "50657567297",
        "commit": "633d4c81e8f66eafdcb02bb1f188db964f7c309e",
        "source": "fa7cfc638d03f01ec5ee2a27959d2318057e18ff",
        "manifest_sha256": "7e193cf544c4bd7dfa5373ccb37c95c4c64e14ff4c15f6c2c1c64a8db0b2628c",
    },
}


def document(mode):
    data = json.loads((ROOT / (mode + ".json")).read_bytes())
    delivery.verify_pin(mode, data["pin"])
    require(
        data["mode"] == mode
        and data["plan"] == stage.PLAN
        and data["projects"] == logic.LOCK
        and data["schema"] == "sv-carrytile-delivery-1"
        and data["tiles"] == "1x1"
        and data["physical"]
        is data["qualified_for_hardware"]
        is data["approved_for_submission"]
        is False
        and data["decision"] == "HOLD"
        and data["gate_result"] == stage.SIGNATURE
        and data["methods"] == [stage.PROGRAMS[i] for i in stage.methods(mode)]
        and not data["fanout"]["violations"]
        and data["electrical_exception"] is False
        and data["relation"]["registers"] == 142
        and data["relation"]["net"] == data["net_sha256"]
        and data["relation"]["mode"] == mode
        and data["placement"]["extent_nm"] == [202080, 154980]
        and len(data["placement"]["state_origins_nm"]) == 142
        and len(data["placement"]["calibration_origins_nm"]) == 143,
        "unexpected layout record",
    )
    return data


def evidence(group, names, *, record=False, raw=False, fetch=False):
    spec = PINS[group]
    job = "feedback-tile-screen" if group == "logic" else "feedback-tile-timing"
    folder = ROOT / group if group == "logic" else ROOT / "timing" / group
    target = folder / "manifest.json"
    if record:
        receipt, files = archives.seal(spec["run"], spec["commit"], job)
    else:
        receipt = json.loads(target.read_bytes())
        files = archives.raw(receipt, job, fetch) if raw or fetch else {}
    info = archives.check(receipt, job)
    require(
        receipt["pin"] == {k: spec[k] for k in ("run", "commit", "manifest_sha256")}
        and info["head_sha"] == spec["source"]
        and digest(formatted(info)) == spec["manifest_sha256"]
        and set(info["files"]) == {PREFIX + n for n in names},
        "unexpected run",
    )
    put(target, formatted(receipt), record)

    def read_file(name, compress=False):
        path = folder / (name + ".gz" if compress else name)
        key = PREFIX + name
        if record and not path.exists():
            put(
                path,
                gzip.compress(files[key], compresslevel=9, mtime=0)
                if compress
                else files[key],
                True,
            )
        buf = gzip.decompress(path.read_bytes()) if compress else path.read_bytes()
        require(
            digest(buf) == info["files"][key] and (not files or buf == files[key]),
            "different file " + name,
        )
        return json.loads(buf)

    return read_file, files


def test(kind, src, sha):
    return {
        "kind": kind,
        "file": src,
        "source": sha,
        "functional_alias": kind == "alias",
        "result": stage.SIGNATURE,
    }


def mapping(**options):
    names = [m + "-logic.json" for m in stage.MODES] + ["tile-screen.json"]
    take, _ = evidence("logic", names, **options)
    screen = take("tile-screen.json")
    require(
        screen["schema"] == "sv-tile-screen-1"
        and screen["manifest"] == logic.LOCK
        and screen["program"] == digest(MAP.encode())
        and screen["approved"] is screen["physical"] is False
        and screen["decision"] == "HOLD"
        and Decimal(screen["gross_tile_um2"]) == logic.AREA
        and set(screen["rows"]) == set(logic.EXPECTED),
        "area setup",
    )
    if any(options.values()):
        require(screen["liberty"] == digest(LIB.read_bytes()), "changed Liberty")
    for label, row in screen["rows"].items():
        order = tuple(map(int, label))
        area = Decimal(row["area_um2"])
        require(
            row["source"] == digest(logic.span.render(order).encode())
            and row["methods"] == [stage.PROGRAMS[i] for i in order]
            and row["local_um2"] == logic.EXPECTED[label]
            and row["same_area"] is (area == Decimal(row["local_um2"]))
            and (area / logic.AREA).quantize(Decimal("0.00001"))
            == Decimal(row["gross_fraction"]),
            "wrong area",
        )
    result = {}
    for mode in stage.MODES:
        doc = document(mode)
        entry = take(mode + "-logic.json")
        rtl = digest(stage.rtl(mode).encode())
        rel = entry["relation"]
        require(
            entry["mode"] == rel["mode"] == mode
            and entry["manifest"] == logic.LOCK
            and entry["schema"] == "sv-tile-logic-1"
            and entry["program"] == screen["program"]
            and entry["liberty"] == screen["liberty"]
            and entry["physical"] is entry["approved"] is False
            and entry["mapped_um2"] > 0
            and (rel["registers"], rel["outputs"], rel["free"]) == (142, 24, 161)
            and rel["topology"]["tap_indices"] == list(stage.TAPS)
            and len(rel["mutants"]) == 9
            and set(rel["mutants"]) == set(doc["relation"]["mutants"])
            and entry["tests"]
            == [
                test("alias", "src/project.v", rtl),
                test("cells", "src/project.v", rtl),
                test("mapped", "mapped.v", rel["net"]),
            ],
            "logic mismatch",
        )
        result[mode] = entry["mapped_um2"]
    require(
        Decimal(str(result["carrytile"])) == Decimal(screen["rows"]["01"]["area_um2"]),
        "sizing mismatch",
    )
    print(
        "Matched",
        sum(row["same_area"] for row in screen["rows"].values()),
        "local sizing runs and",
        len(result),
        "mapped proofs",
    )
    return result


def summaries(group, **options):
    modes = PAIRS[group]
    names = [m + "-routed.json" for m in modes] + [
        f"{m}-{c}.{ext}" for m in modes for c in CORNERS for ext in ("rpt", "json")
    ]
    take, files = evidence(group, names, **options)
    tables = {}
    for mode in modes:
        doc = document(mode)
        report = digest(formatted(doc))
        check = take(mode + "-routed.json")
        require(
            check
            == {
                "mode": mode,
                "schema": "sv-tile-routed-1",
                "physical": False,
                "approved": False,
                "report": report,
                "test": test("routed", "routed.v", doc["net_sha256"]),
            },
            "routed simulation identity",
        )
        samples = {}
        for c in CORNERS:
            stem = mode + "-" + c
            frame = take(stem + ".rpt", True)
            if files:
                raw = files[PREFIX + stem + ".json"]
                fresh = timing.decode(json.loads(raw), mode, c, doc)
                require(
                    formatted(fresh)
                    == files[PREFIX + stem + ".rpt"]
                    == formatted(frame),
                    "timing replay changed",
                )
            samples[c] = frame
        tables[mode] = samples
        print("Verified", mode, "three corners and four functional views", flush=True)
    return tables, files


def run(record=False, raw=False, fetch=False):
    require(
        digest(stage.LOCK.read_bytes()) == logic.LOCK
        and stage.manifest() == stage.LOCK.read_bytes(),
        "changed registration",
    )
    if record or raw or fetch:
        verify(fetch)
    opts = {"record": record, "raw": raw, "fetch": fetch}
    areas = mapping(**opts)
    tables = {}
    for group in PAIRS:
        cohort, _ = summaries(group, **opts)
        tables.update(cohort)
    require(tuple(tables) == stage.MODES, "missing pair")
    return areas, tables


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    cli.add_argument(
        "--raw",
        action="store_true",
        help="decode reports from the local evidence objects",
    )
    cli.add_argument(
        "--fetch",
        action="store_true",
        help="obtain missing public reports and decode each stated path",
    )
    args = cli.parse_args()
    run(**vars(args))
