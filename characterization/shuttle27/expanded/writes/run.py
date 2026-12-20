"""Bind the selected sources and complete functional carrier run to one receipt."""

import argparse
import base64
import shutil
import zlib
from pathlib import Path

from manufacturing.records import digest, formatted, require

from .. import checker, panel
from .. import simulation as sim
from . import design as d
from . import operations

FREEZE = "e0cb6782f7ca2a689a1a1d79790cc54d4f813c12"
PRED = "3c822238adab1c50f36b198a3b4f50915e024e0db416a2a4174e9075ec69e491"
CARRIER = "853ad7b1dadb4a3d1e1368bb4e389e1777fc871b2c00c19e2decdce9f3decd35"
CALL = ["vvp", "-i", "instrument.vvp"]
OBSERVATIONS = ("receipt.json", "run.log", "captures.bin")


def adapter(data, *, addresses=(291, 355), expected=CARRIER):
    """Install an explicit command adapter between wrapper and macro at two selected macros."""
    require(digest(data) == expected, "new carrier needs separate validation")
    body = data.decode()
    current = ".uio_in  (uio_in)"
    variant = """.uio_in  (shuttle_trial.changed ?
                    ((uio_in == 8'h84) ? 8'h8a :
                     (uio_in == 8'h8a) ? 8'h84 : uio_in) : uio_in)"""
    for address in addresses:
        start = body.index("tt_um_trial" + str(address) + " tt_um_I (")
        end = body.index(");", start)
        part = body[start:end]
        require(part.count(current) == 1, "command port")
        body = body[:start] + part.replace(current, variant) + body[end:]
    require(
        body.count(variant) == 2 and body.replace(variant, current).encode() == data,
        "intervention not isolated",
    )
    return body.encode()


def harness(addresses=panel.ADDRESSES):
    first = (d.ROOT.parent / "testbench.sv").read_bytes()
    require(
        digest(first)
        == "02234c9e6c87e140a59065e3749d909a427ab171daa1466ec06c66e943ef1d05",
        "original testbench changed",
    )
    setup = first.split(b"  task row(")[0]
    lines = [f"  wire [7:0] receiver[0:{len(addresses) - 1}];"]
    for i, addr in enumerate(addresses):
        mux, block = divmod(addr, 32)
        path = f"carrier.tt.top_I.branch[{mux}].check_mask.block[{block}].um_I.block_{mux}_{block}.tt_um_I"
        lines.append(f"  assign receiver[{i}]={path}.uio_in;")
    return (
        setup + ("\n".join(lines) + "\n").encode() + (d.ROOT / "probe.sv").read_bytes()
    )


def order(kind, modes=panel.MODES):
    entries = []
    for key in panel.sources(kind, modes):
        path = Path(key)
        if path.is_absolute():
            rel = "external/" + path.relative_to(panel.s.CACHE).as_posix()
        else:
            rel = "adapter.v" if key == "tt_user_module.v" else key
        entries.append(rel)
    entries.append("observe.sv")
    return entries


def script(kind, modes=panel.MODES):
    return [
        "iverilog",
        "-g2012",
        "-DSIM",
        "-DRTL_TESTBENCH",
        *["-D" + v for v in sim.DEFINES[kind]],
        "-I.",
        "-s",
        "shuttle_trial",
        "-o",
        "instrument.vvp",
        *order(kind, modes),
    ]


def inventory(kind, modes=panel.MODES):
    return order(kind, modes) + [
        "tt_defs.vh",
        "probe.svh",
        "rom.vmem",
        "shots.txt",
        "assembly.json",
    ]


def source_hashes(kind, folder, modes=panel.MODES):
    return {k: digest((folder / k).read_bytes()) for k in inventory(kind, modes)}


def bind(kind, folder, fetch, native):
    manifest = panel.build(folder, fetch, native)
    checker.assembly(formatted(manifest))
    shots, expected, receipt = operations.programs()
    require(
        receipt == (d.ROOT / "predictions.json").read_bytes()
        and digest(receipt) == PRED,
        "changed predictions",
    )
    for key in order(kind):
        if key.startswith("external/"):
            path = folder / key
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(panel.s.CACHE / key[9:], path)
    (folder / "adapter.v").write_bytes(
        adapter((folder / "tt_user_module.v").read_bytes())
    )
    (folder / "observe.sv").write_bytes(harness())
    (folder / "shots.txt").write_bytes(shots)
    return source_hashes(kind, folder), b"".join(expected[k] for k in operations.PASSES)


def build_id(folder):
    """Do not export host paths, simulator code, or vendor sources."""
    f = folder / "instrument.vvp"
    with f.open("rb") as handle:
        handle.readline(1024)
        version = handle.readline(256).decode("ascii").strip()
    require(version == checker.VERSION, "compiler changed")
    return {
        "compiled_sha256": digest(f.read_bytes()),
        "compiler_version": version,
        "drivers": {
            name: digest(Path(shutil.which(name)).read_bytes())
            for name in ("iverilog", "vvp")
        },
        "compiled_bytes": f.stat().st_size,
    }


def simulation(kind, folder, fetch=False, native=False):
    hashes, expected = bind(kind, folder, fetch, native)
    commands = script(kind)
    rc, log = sim.run_process(folder, "compile", commands, 3600)
    require(
        rc == 0 and not log,
        "build failure or warning " + log[-1200:].decode(errors="replace"),
    )
    identity = build_id(folder)
    print(
        kind, *[identity[k] for k in ("compiled_bytes", "compiled_sha256")], flush=True
    )
    rc, transcript = sim.run_process(folder, "run", CALL, 31200)
    require(
        rc == 0 and b"COMPLETE 1056 14784 85440" in transcript,
        "failed " + repr(transcript[-700:]),
    )
    require(
        hashes == source_hashes(kind, folder) and identity == build_id(folder),
        "source or image changed during run",
    )
    actual = (folder / "captures.bin").read_bytes()
    require(actual == expected, "new acquisition contradicts the frozen prediction")
    templates = (
        {k: digest((folder / k).read_bytes()) for k in checker.NATIVE} if native else {}
    )
    require(not native or templates == checker.NATIVE, "native generator changed")
    report = {
        "kind": kind,
        "source_sha256": hashes,
        "compile": commands,
        "execute": CALL,
        "identity": identity,
        "compile_stdout_sha256": digest(log),
        "outputs": {"run.log": digest(transcript), "captures.bin": digest(actual)},
        "native": templates,
        "predictions": PRED,
        "freeze": FREEZE,
        "simulated": True,
        "physical": False,
        "approved": False,
        "assigned": False,
        "decision": "HOLD",
    }
    body = formatted(report)
    (folder / "receipt.json").write_bytes(body)
    print(
        "Checked",
        len(actual),
        "received bytes for",
        kind,
        "receipt",
        digest(body),
        "HOLD",
        flush=True,
    )


def notices(folder):
    # Preserve the source observations, including deliberately incorrect replies.
    items = [(folder / f).read_bytes() for f in OBSERVATIONS]
    raw = b"".join([len(v).to_bytes(4, "big") + v for v in items])
    encoded = base64.b64encode(zlib.compress(raw, 9)).decode("ascii")
    chunks = [encoded[i : i + 2950] for i in range(0, len(encoded), 2950)]
    require(len(chunks) <= 16, "run data too large for transport")
    for i, part in enumerate(chunks):
        print(
            f"::notice title=WriteCapture {i + 1} of {len(chunks)}::" + part, flush=True
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("kind", choices=panel.MODELS)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--native", action="store_true")
    cli.add_argument("--notices", action="store_true")
    opt = cli.parse_args()
    simulation(opt.kind, opt.folder, opt.fetch, opt.native)
    if opt.notices:
        notices(opt.folder)
