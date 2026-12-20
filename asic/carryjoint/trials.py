"""Freeze bus commands using signed path endpoints only, before gate support tests."""

import argparse
import gzip
import json

from asic.carryspan import cover, hybrid, timing, verify_mixed
from asic.offset.logic import MAP
from asic.offset.proof import LIB
from asic.recurrence import archives
from characterization.library import verify
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

from . import delivery, stage

ROOT = delivery.RECORDS
PREFIX = "audit/carryline-reports/"
# Each pair has its own source, report and verdict. Keep the adverse layout.
RUNS = {
    "60": {
        "logic": {
            "job": "feedback-joint60-logic",
            "run": "50637519441",
            "commit": "8bcbfa19b74324a66c263bcf11ad0d7b220720b0",
            "source": "f529c8c43debfa10785e136306a19e8ccf61035b",
            "manifest_sha256": "a98b3a3768663bb941f7fb80b2c132e682e8654675f2bcf03ec082cf240713b5",
            "count": 2,
            "size": 7600,
        },
        "timing": {
            "job": "feedback-joint60-timing",
            "run": "50637500901",
            "commit": "74b64728c27eeb84f90515daaa4e98af9b32cdd3",
            "source": "f529c8c43debfa10785e136306a19e8ccf61035b",
            "manifest_sha256": "d5942c4fb7895848776a47b472e6bde560082763c6d1229d6bda40431e4a4e34",
            "count": 12,
            "size": 58736531,
        },
    },
    "64": {
        "logic": {
            "job": "feedback-joint-logic",
            "run": "50634682426",
            "commit": "37d0e5257c45b59e40cfc655d3235db4f5433c5f",
            "source": "b1d8e4db0f6084133049dd8030687342aa686c0e",
            "manifest_sha256": "f66182c27ea0eb31d373c429561e5fab8fefd2bdceba06b7428dfc753bea311a",
            "count": 2,
            "size": 7584,
        },
        "timing": {
            "job": "feedback-joint-timing",
            "run": "50634784872",
            "commit": "954ff89a4986caabd848f7cf6cff9b7a9bd0b00c",
            "source": "b1d8e4db0f6084133049dd8030687342aa686c0e",
            "manifest_sha256": "026aa2edf4ad5cfb25dc8633ea339c8d7e1f822294d956876228832a35e76f56",
            "count": 12,
            "size": 58644524,
        },
    },
}


def modes(density):
    require(density in RUNS, "unknown layout pair")
    return stage.MODES[:2] if density == "64" else stage.MODES[2:]


def doc(mode):
    info = json.loads((ROOT / (mode + ".json")).read_bytes())
    delivery.verify_pin(mode, info["pin"])
    require(
        info["mode"] == mode
        and info["decision"] == "HOLD"
        and info["electrical_exception"] is bool(info["fanout"]["violations"])
        and info["approved_for_submission"] is info["physical"] is False
        and info["relation"]["net"] == info["net_sha256"]
        and info["relation"]["registers"] == 334
        and info["plan"] == stage.PLAN,
        "delivery mismatch",
    )
    return info


def put(path, data, record=False):
    if record and not path.exists():
        path.parent.mkdir(exist_ok=True, parents=True)
        with path.open("xb") as handle:
            handle.write(data)
    require(path.read_bytes() == data, "different record " + path.name)


def evidence(density, kind, names, *, record=False, raw=False, fetch=False):
    group = RUNS[density][kind]
    job = group["job"]
    folder = ROOT / density / kind
    target = folder / "manifest.json"
    if record:
        pin, files = archives.seal(group["run"], group["commit"], job)
    else:
        pin = json.loads(target.read_bytes())
        files = archives.raw(pin, job, fetch) if raw or fetch else {}
    header = archives.check(pin, job)
    require(
        pin["pin"] == {k: group[k] for k in ("run", "commit", "manifest_sha256")}
        and header["head_sha"] == group["source"]
        and digest(formatted(header)) == group["manifest_sha256"]
        and set(header["files"]) == {PREFIX + k for k in names},
        "wrong job",
    )
    put(target, formatted(pin), record)
    return folder, header, files


def logic(density, **options):
    names = [m + "-logic.json" for m in modes(density)]
    folder, meta, raw = evidence(density, "logic", names, **options)
    for mode, name in zip(modes(density), names, strict=True):
        item = doc(mode)
        path = folder / name
        payload = raw[PREFIX + name] if raw else path.read_bytes()
        require(digest(payload) == meta["files"][PREFIX + name], "logic hash")
        report = json.loads(payload)
        if options["raw"] or options["record"] or options["fetch"]:
            require(
                report["liberty"] == digest(LIB.read_bytes()),
                "different mapping library",
            )
        part = report["relation"]
        require(
            report["schema"] == "sv-joint-logic-1"
            and report["manifest"] == delivery.LOCK
            and report["mode"] == mode == part["mode"]
            and report["physical"] is report["approved"] is False
            and report["program"] == digest(MAP.encode())
            and report["mapped_um2"] > 0
            and report["routed"] == {**item["relation"], "topology": item["registers"]}
            and (part["registers"], part["outputs"], part["free"]) == (334, 24, 353)
            and sorted(part["mutants"]) == sorted(report["routed"]["mutants"])
            and len(part["mutants"]) == 9,
            "changed proof",
        )
        rtl = digest(stage.rtl(mode).encode())
        tests = [
            ("alias", "src/project.v", rtl),
            ("cells", "src/project.v", rtl),
            ("mapped", "mapped.v", part["net"]),
            ("routed", "routed.v", item["net_sha256"]),
        ]
        require(
            report["tests"]
            == [
                {
                    "kind": k,
                    "source": h,
                    "file": f,
                    "result": stage.SIGNATURE,
                    "functional_alias": k == "alias",
                }
                for k, f, h in tests
            ],
            "gate test contract",
        )
        put(path, payload, options["record"])
        print(
            mode,
            report["mapped_um2"],
            "um2 mapped, 4 functional comparisons",
            flush=True,
        )


def summaries(density, **options):
    names = [
        f"{m}-{c}.{ext}"
        for m in modes(density)
        for c in CORNERS
        for ext in ("rpt", "json")
    ]
    folder, meta, raw = evidence(density, "timing", names, **options)
    tables = {}
    for mode in modes(density):
        document = doc(mode)
        entries = {}
        for c in CORNERS:
            stem = f"{mode}-{c}"
            key = PREFIX + stem + ".rpt"
            file = folder / (stem + ".rpt.gz")
            if options["record"] and not file.exists():
                put(file, gzip.compress(raw[key], compresslevel=9, mtime=0), True)
            reduced = gzip.decompress(file.read_bytes())
            require(digest(reduced) == meta["files"][key], "different paths")
            frame = json.loads(reduced)
            if raw:
                result = timing.decode(
                    json.loads(raw[PREFIX + stem + ".json"]), mode, c, document
                )
                require(
                    formatted(result) == raw[key] == reduced, "different interpretation"
                )
            entries[c] = frame
        tables[mode] = entries
    return tables, raw


def design(sample, mode):
    # Lexical sign order matches the earlier frozen JSON and independent verifier.
    entries = {sign: cover.plan(sample, 8, sign) for sign in ("fall", "rise")}
    return {
        "group": "joint",
        "signs": entries,
        "timing": {c: digest(formatted(v)) for c, v in sample.items()},
        "electrical_exclusion": doc(mode)["electrical_exception"],
    }


def baseline(density, tables):
    """Retain an unsuccessful prospect just as explicitly as a successful one."""
    reports = {}
    for mode in modes(density):
        sample = tables[mode]
        proposal = design(sample, mode)
        gaps = {}
        for sign, columns in proposal["signs"].items():
            lanes = hybrid.required(columns)
            require(
                verify_mixed.classes(sample, sign, 8) == lanes, "operand classification"
            )
            missing = []
            limits = hybrid.lower(lanes)
            for p, (bound, weights) in enumerate(limits):
                try:
                    hybrid.realize(lanes, bound, p)
                except ValueError as exc:
                    if str(exc) != "lower bound not tight":
                        raise
                    missing.append(
                        {"private": p, "broadcast_bound": bound, "weights": weights}
                    )
            gaps[sign] = {
                "budgets": len(limits),
                "lanes": [sorted(s) for s in lanes],
                "uncertified": missing,
            }
            print(mode, sign, len(limits), "budgets, missing", missing, flush=True)
        item = {
            "timing": proposal["timing"],
            "signs": gaps,
            "electrical_exclusion": proposal["electrical_exclusion"],
        }
        try:
            solution = hybrid.solve(mode, proposal)
        except ValueError as exc:
            if str(exc) != "lower bound not tight" or not any(
                v["uncertified"] for v in gaps.values()
            ):
                raise
            item["status"] = "incomplete"
            item["reason"] = str(exc)
        else:
            require(
                not any(v["uncertified"] for v in gaps.values()), "unexpected success"
            )
            cost, tx, certs = verify_mixed.verify_sample(
                (mode, solution), proposal, sample
            )
            item.update(
                status="certified",
                mixed=cost,
                transactions=tx,
                certificates=certs,
                commands_sha256=digest(formatted(solution["transactions"])),
            )
        reports[mode] = item
    return {
        "schema": "sv-joint-original-1",
        "density_percent": int(density),
        "registration": delivery.LOCK,
        "method": hybrid.PLAN,
        "physical": False,
        "approved": False,
        "layouts": reports,
        "complete": all(row["status"] == "certified" for row in reports.values()),
    }


def main(density, record=False, raw=False, fetch=False, bind_decision=False):
    if record or raw or fetch:
        verify(fetch)
    options = {"record": record, "raw": raw, "fetch": fetch}
    logic(density, **options)
    tables, _ = summaries(density, **options)
    result = baseline(density, tables)
    output = formatted(result)
    put(ROOT / density / "original.json", output, record or bind_decision)
    print(
        density,
        digest(output),
        "All budgets certified",
        result["complete"],
        "No hardware trials.",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("density", choices=RUNS)
    parser.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--raw", action="store_true")
    parser.add_argument("--bind-decision", action="store_true", help=argparse.SUPPRESS)
    main(**vars(parser.parse_args()))
