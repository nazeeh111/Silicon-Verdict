"""Recreate the nine digital trials, then compare all bytes with the archived runs."""

import argparse
import io
import re
import zipfile
from pathlib import Path

from manufacturing.records import digest, formatted, require

from ... import checker, independent, panel, simulation
from ...relocation import harness, scan
from ...relocation.records import expected_streams
from .. import assemble, place, records
from . import prepare, simulate

ROOT = Path(__file__).resolve().parent
RUN = 51950994302
COMMIT = "508e8c8ff091332d5ce854b01cb9a921b1ea0879"
ARCHIVES = {
    "ideal": (
        160622661147,
        17915005253,
        562261,
        "b97debc1e7a2b0973e366b76da95b1889e269ef748d8f556ad2329285c0fa4cc",
    ),
    "cells": (
        160622661097,
        17913479784,
        562246,
        "68d252b962b1abd1c8497bd15e1fe1fdcb3bfe414aff915bfbc84c6fb0efef55",
    ),
    "routed": (
        160622660936,
        17914009407,
        562286,
        "793a0147bc3fa48ca45ec8517fb800337f8506a8fff8e43a9bf87c1a7d3dc8ce",
    ),
}
SUMMARY = ROOT / "evidence.json"


def transcript(item, phase, codes):
    """Predict the changed selectors and the time spent reaching them."""
    output = {}
    for index, trial in item[phase]["logs"].items():
        prior = ("\n".join(trial["lines"]) + "\n").encode("ascii")
        require(digest(prior) == trial["sha256"], "baseline transcript")
        lines = []
        for line in trial["lines"]:
            parts = line.split()
            if parts[0] in ("BANK", "SLOT"):
                j = int(parts[1])
                require(int(parts[2]) == prepare.p.ADDRESSES[j], "baseline selector")
                parts[2] = str(codes[j])
                line = " ".join(parts)
            if line == "REJECT selector expected=420 observed=421":
                line = f"REJECT selector expected={codes[0]} observed={codes[0] + 1}"
            lines.append(line)
        # address(id) counts up from zero, with two 50 ns waits per step.
        # Each injected error terminates within slot 0, including the extra
        # step on fault 1 that is common to both runs.
        visits = 1 if int(index) else (8 if phase == "reference" else 6)
        steps = sum(codes[:visits]) - sum(prepare.p.ADDRESSES[:visits])
        pattern = (
            r"( +Time: )(\d+)(  Scope: shuttle_trial\.\w+)"
            if int(index)
            else r"(testbench\.sv:\d+: \$finish called at )(\d+)( \(1ps\))"
        )
        terminal = re.fullmatch(pattern, lines[-1])
        require(terminal is not None, "unexpected simulator time report")
        time_ps = int(terminal[2]) + steps * 100_000
        lines[-1] = f"{terminal[1]}{time_ps}{terminal[3]}"
        content = ("\n".join(lines) + "\n").encode("ascii")
        simulate.accept(codes, phase, int(index), trial["exit"], content)
        output[index] = (trial["exit"], content)
    require(
        set(output) == set(map(str, range(1 + len(harness.CONTROL[phase])))),
        "missing controls",
    )
    return output


def recover(model, assemblies, streams):
    """Define an exact byte prediction for each file, independent of the new ZIP."""
    previous = records.read("receipts.json", records.LOG)["trials"][model]
    require(
        previous["simulator"] == checker.VERSION
        and previous["flags"] == simulation.DEFINES[model],
        "different simulator",
    )
    files = {"inputs.json": formatted(assemblies)}
    require(digest(files["inputs.json"]) == simulate.PIN, "incorrect input stream")
    for name, codes in prepare.CASES.items():
        case = assemblies["cases"][name]
        require(
            case["name"] == name
            and case["addresses"] == list(codes)
            and case["files"]["probe.svh"] == digest(panel.probes(codes)),
            "wrong panel",
        )
        part = {"assembly.json": formatted(case), "build.log": b""}
        observation = {
            **place.HOLD,
            "case": name,
            "model": model,
            "compiler": checker.VERSION,
            "flags": simulation.DEFINES[model],
            "assemblies": simulate.PIN,
            "assembly": digest(part["assembly.json"]),
            "phases": {},
        }
        for phase, filename in harness.RAW.items():
            raw = streams[filename]
            key = "reference" if phase == "reference" else "preload"
            require(
                len(raw) == previous[phase]["bytes"]
                and digest(raw) == previous[phase]["sha256"] == case[key],
                "incorrect observations",
            )
            part[filename] = raw
            logs = {}
            for index, (code, buf) in transcript(previous, phase, codes).items():
                part[phase + "-" + index + ".log"] = buf
                logs[index] = {"exit": code, "sha256": digest(buf), "bytes": len(buf)}
            observation["phases"][phase] = {
                "bytes": len(raw),
                "sha256": digest(raw),
                "logs": logs,
            }
        part["run.json"] = formatted(observation)
        files.update({name + "/" + file: content for file, content in part.items()})
    require(len(files) == 43, "incomplete output")
    return files


def compare(blob, expected, length, sha):
    require(len(blob) == length and digest(blob) == sha, "ZIP identity")
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        require(
            len(z.infolist()) == len(expected) and set(z.namelist()) == set(expected),
            "ZIP inventory",
        )
        for entry in z.infolist():
            name = entry.filename
            want = expected[name]
            require(
                entry.file_size == len(want) and z.read(entry) == want,
                "wrong archive bytes " + name,
            )
    return len(expected)


def manifest(streams, inputs):
    documents = {}
    copies = {}
    for model in panel.MODELS:
        expected = recover(model, inputs, streams)
        job, artifact, n, checksum = ARCHIVES[model]
        records_per_case = {}
        for name in prepare.CASES:
            prefix = name + "/"
            body = {
                k[len(prefix) :]: digest(v)
                for k, v in expected.items()
                if k.startswith(prefix)
            }
            records_per_case[name] = {
                "receipt": body["run.json"],
                "contents": digest(formatted(body)),
            }
        documents[model] = {
            "job": job,
            "artifact": artifact,
            "zip_bytes": n,
            "zip_sha256": checksum,
            "file_count": len(expected),
            "total_bytes": sum(map(len, expected.values())),
            "cases": records_per_case,
        }
        copies[model] = expected
    result = {
        **place.HOLD,
        "schema": "sv-forced-digital-1",
        "source": COMMIT,
        "run": RUN,
        "placement": simulate.PIN,
        "map": place.SNAPSHOT,
        "registration": prepare.REV,
        "protocol": prepare.PLAN,
        "streams": {
            k: {"sha256": digest(v), "bytes": len(v)} for k, v in streams.items()
        },
        "models": documents,
        "trials_per_execution": {"reference": 384, "preload": 14256},
        "controls_per_execution": 7,
    }
    return result, copies


def audit(raw=None, export=None):
    inputs = simulate.assemblies()
    prepare.selected()
    streams = expected_streams()
    independent.validate(streams["observed.bin"])
    scan.validate(streams["preload.bin"])
    doc, copies = manifest(streams, inputs)
    require(formatted(doc) == SUMMARY.read_bytes(), "different archive expectation")
    for model, files in copies.items():
        if raw is not None:
            job, artifact, n, sha = ARCHIVES[model]
            verified = compare((raw / (model + ".zip")).read_bytes(), files, n, sha)
            print(
                "Verified", model, job, artifact, sha, verified, "members", flush=True
            )
        else:
            print(
                "Reconstructed",
                model,
                len(files),
                "members, without downloading the original ZIP",
            )
        if export is not None:
            root = export / model
            assemble.write(root, {"inputs.json": files["inputs.json"]})
            for key in prepare.CASES:
                assemble.write(
                    root / key,
                    {
                        k.split("/")[1]: v
                        for k, v in files.items()
                        if k.startswith(key + "/")
                    },
                )
    print(digest(formatted(doc)), "9 logical trials, 63 fault controls. HOLD.")
    return doc


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--raw",
        type=Path,
        help="directory containing the three unmodified archives named by model",
    )
    cli.add_argument(
        "--export", type=Path, help="new directory for the exact file copies"
    )
    opts = cli.parse_args()
    if opts.export:
        require(not opts.export.exists(), "choose a new output directory")
    audit(**vars(opts))
