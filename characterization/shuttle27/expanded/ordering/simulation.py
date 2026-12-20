"""Run the frozen address replay on the eight-block and two-strip carriers."""

import argparse
import base64
import json
import shutil
import zlib
from pathlib import Path

from manufacturing.records import digest, formatted, require

from .. import panel
from .. import simulation as sim
from ..writes import run
from . import carrier, project

LOCK = "a1e186d0d16697aedcfb29a443b9a70b7792688d699d2ff7a32ccc4e5ae0fa22"
FORECAST = "e283b672f5c604c65c13ab01ef42de33814439ca"
ASSEMBLIES = {
    "panel": sim.ASSEMBLY,
    "strips": "b80e2e9642f96423bac611454ddcce30155a094924faa5d0cb8045b440a30bc4",
}
ADAPTERS = {
    "panel": "ef5bb75759687c3b9853ff30cf482ba19ec9c8eccf4d00af5b047b4319d924d9",
    "strips": "802acbce6372f4ac389b6950c643a9aa44ffd9fd01eaae28942f10ea30920c09",
}
SUFFIX = {"panel": "480 6720 33984", "strips": "384 5376 22272"}
SIZES = {"panel": (25344, 8640), "strips": (5568,) * 4}


def forecast(study):
    body = project.PREDICTIONS.read_bytes()
    require(digest(body) == LOCK, "predictions")
    shots, response, result = project.derive(study)
    require(
        result == json.loads(body)["studies"][study]
        and len(response) == sum(SIZES[study]),
        "program mismatch",
    )
    return shots, response


def prepare(study, kind, folder, fetch, native):
    files = carrier.build(study, folder, fetch, native)
    require(digest(formatted(files)) == ASSEMBLIES[study], "wrong assembly")
    for k in run.order(kind, carrier.names(study)):
        if k.startswith("external/"):
            target = folder / k
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(panel.s.CACHE / k[9:], target)
    adapter = carrier.adapter(study, folder)
    require(digest(adapter) == ADAPTERS[study], "unexpected adapter")
    (folder / "adapter.v").write_bytes(adapter)
    (folder / "observe.sv").write_bytes(carrier.harness(study))
    shots, reference = forecast(study)
    (folder / "shots.txt").write_bytes(shots)
    return reference


def lines(study):
    expected = [
        sim.expected_log()[0].replace(
            "544 8", "544 2" if study == "strips" else "544 8"
        ),
        "CONTROLS 256 256",
    ]
    for i, size in enumerate(SIZES[study]):
        count = 384 if not i and study == "panel" else 96
        expected.append(f"PASS {i} {count} {14 * count} {size}")
    return expected + ["COMPLETE " + SUFFIX[study]]


def build(study, kind, folder, fetch, native):
    ref = prepare(study, kind, folder, fetch, native)
    names = carrier.names(study)
    inputs = run.source_hashes(kind, folder, names)
    cmd = run.script(kind, names)
    rc, log = sim.run_process(folder, "compile", cmd, 4200)
    require(rc == 0 and not log, "compiler " + log[-1380:].decode(errors="replace"))
    image = run.build_id(folder)
    print(study, kind, image["compiled_sha256"], flush=True)
    rc, out = sim.run_process(folder, "run", run.CALL, 28800)
    rows = out.decode("ascii").splitlines()
    require(
        rc == 0 and rows[:-1] == lines(study) and "$finish" in rows[-1],
        "incomplete " + repr(rows[-5:]),
    )
    raw = (folder / "captures.bin").read_bytes()
    require(raw == ref, "wrong reply")
    require(
        inputs == run.source_hashes(kind, folder, names)
        and image == run.build_id(folder),
        "changed input or simulator",
    )
    upstream = (
        {
            s: digest((folder / s).read_bytes())
            for s in ("native-tt_defs.vh", "native-tt_user_module.v")
        }
        if native
        else {}
    )
    record = {
        "study": study,
        "model": kind,
        "freeze": FORECAST,
        "prediction": LOCK,
        "image": image,
        "templates": upstream,
        "inputs": inputs,
        "compile": cmd,
        "execute": run.CALL,
        "compiler_log": digest(log),
        "outputs": {"captures.bin": digest(raw), "run.log": digest(out)},
        "decision": "HOLD",
        "submitted": False,
        "physical": False,
        "approved": False,
        "assigned": False,
    }
    body = formatted(record)
    (folder / "receipt.json").write_bytes(body)
    print(study, kind, "verified", len(raw), "bytes, receipt", digest(body), flush=True)


def emit(root):
    # Only our records and digital pin observations. Neither project sources
    # nor the third-party inputs or the compiled executable are included.
    files = [
        (root / k / n).read_bytes() for k in project.STUDIES for n in run.OBSERVATIONS
    ]
    packet = b"".join(len(v).to_bytes(4, "big") + v for v in files)
    text = base64.b64encode(zlib.compress(packet, 9)).decode("ascii")
    parts = [text[i : i + 2750] for i in range(0, len(text), 2750)]
    require(1 <= len(parts) <= 16, "notice size")
    for i, part in enumerate(parts):
        print(
            f"::notice title=AddressReplay {i + 1} of {len(parts)}::" + part, flush=True
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("model", choices=panel.MODELS)
    cli.add_argument("output", type=Path)
    cli.add_argument("--study", choices=project.STUDIES)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--native", action="store_true")
    cli.add_argument("--notices", action="store_true")
    args = cli.parse_args()
    require(
        not args.notices or args.native and not args.study,
        "notices only for complete native checks",
    )
    for part in (args.study,) if args.study else ("strips", "panel"):
        build(part, args.model, args.output / part, args.fetch, args.native)
    if args.notices:
        emit(args.output)
    print("No device observations. HOLD", flush=True)
