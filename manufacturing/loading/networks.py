"""Read the portable post-fill network certificates from Git.

The portable graph never enters the default working tree. Receipts are
small, and each network can be recomputed without retaining a second copy.
"""

import argparse
import json

from asic.recurrence import archives
from manufacturing.records import digest, formatted, require

from . import carry, check_carry

STRICT = {
    "strict-carryjoint": [
        "aad594578b0c99f1fe226468d36e65792886debc",
        "50655744759",
        "856f1f97419a0abd9f50b1ec913b96df061abd43",
        "435181d3278a6deae1db5928ce7d66801d46f118487810043be0b4a0fcc5a13d",
        8437032,
        "f4c3ff80cb48bfc6ace6e899f036d0eb34c09c28d66bd799e57fec681ff2e1fc",
    ],
    "strict-carryflipjoint": [
        "aad594578b0c99f1fe226468d36e65792886debc",
        "50655758687",
        "299f92cc8191f3f5f0eea459d5111cfde8d0f485",
        "2b41d04516964ad98a5d7039d40a2c33e03800a1e176dd2787b49072cc53b7ff",
        8385465,
        "160675d3df44fde179d427c0ade40442fc85d6e3592ee196bd2d4af108dbfb21",
    ],
    "strict-carryjoint60": [
        "aad594578b0c99f1fe226468d36e65792886debc",
        "50655782904",
        "96468e843b722062c19acabb6978d6ac99b51f21",
        "33c813c9635ff559b4448a98c9d874a3cb067f52b8a3a44613b68a800a16e6a9",
        8470230,
        "80a86a16556401138f51ab20238be5029f40159d2cf552a651f5e9e85a43747d",
    ],
    "strict-carryflipjoint60": [
        "aad594578b0c99f1fe226468d36e65792886debc",
        "50655794847",
        "74786af4dec7b21e2680ee5e354c8b05986ddb33",
        "01526fa5452f926904e97f24193077f635faf55fde9474360c299df8fe91ba50",
        8449326,
        "0fda44d04609c9eb5926c57fd8dc2a0456257ae6641bd99c0d1180c9f63a622a",
    ],
}
JOINT = {
    "carryjoint60": [
        "db1906b7ed4b16b9286f1d324b7958268342d687",
        "50645808886",
        "5a83867b7ee3100e561b73a3ad17bc9cf0302ebd",
        "6cfc1b8eaeff4b1b24077ab559edac068294713291fb89c7dd4ae8f725267a34",
        8455059,
        "0140b2b2629e6668453da5de73d7de543403768c2e68447efd2ac5c256ef41fe",
    ],
    "carryflipjoint60": [
        "db1906b7ed4b16b9286f1d324b7958268342d687",
        "50645832564",
        "3c884fa47ba71c14f6e9bdadfd76a05d268965af",
        "5260697b31fed445965fa5c8771eda59775cfd03383685f54ae5c613661f7d6f",
        8662033,
        "0d9984a4436896a47a1d836af24e6f7ca37dd1e741cade823b89c15b0f79487f",
    ],
    "carryjoint": [
        "3194c7de9928209f8969ae96fa2450e50e9b9cef",
        "50643680369",
        "37ee3831e6c5df4de7b2e5bad9e5f4751e5d6e00",
        "e7ae5223b2970b5b234d81cad24fc9a8ee8d045ae9b77777af44d2c3e37b266c",
        8459105,
        "b03cf4108b99c21b65a4772dcb04f01c7053e02a9b9416132b60458503647f19",
    ],
    "carryflipjoint": [
        "3194c7de9928209f8969ae96fa2450e50e9b9cef",
        "50643701730",
        "33d6e4d7c0a992b85ad5d6cad7f7af81ecb7f99c",
        "0b195d565e2005fb0be2b20bc9cced86235e8ee0a0c3a3af866198232e32d995",
        8618727,
        "ae2e36c40fec15d47ea7c18d586c54b883231d199b58288fc740f46510e9bfc4",
    ],
}
PINS = {
    "carryspan": [
        "50609152365",
        "642f3e79e941af38d2dda65bdc9c6152b294a29f",
        "68e5732199ea704b4a10232685311807c417be8be24df9306002bfab99920b12",
        5033385,
        "2cebdd0ae3592fc8413310d7ac3888819d46c6a3897638468f837c9f553ad2ca",
    ],
    "carryflipspan": [
        "50609162178",
        "f971ea773dd5e668e9aa974bbb8f794acb2a0891",
        "8536ab7b61a95b39344b820a8885c2e19651ccc2a21e3f09f2f3c85b7dafaf08",
        5040507,
        "93d5b4cd0a082a5f481815adc18ac3005cdee19fcab7e8606bc8ff70662efa91",
    ],
    "carryspace": [
        "50609191791",
        "8d5e89e790e282e6db2e8b021e364d0614bd15f6",
        "fd9584ca89fa902d5412b733e4150b5240e269cc38ac6a3f45f62f1cdc4efc8c",
        8387158,
        "258c3e9667b362c3367db21331914191109f31c57f242a782692f6e85e50dca7",
    ],
    "carryflipspace": [
        "50609204361",
        "20c25e5cc45c780ad7b953da9d6642b2a7e213ca",
        "a1335836ec92b349809728396bb1758cc54c7faa0309f40e0fbbf052ca69742b",
        8333596,
        "3b47c45b3a97e1dbe3f1c6e579113b897614ffe730a019819f282176dae3c88d",
    ],
}
JOB = "feedback-carry-verify-load"
SOURCE = "f258209854d0a9efe06f3cd65ca3c5e47e762b87"


def load(mode, record=False, raw=False, fetch=False):
    if mode in STRICT:
        revision, run, sha, manifest, size, h = STRICT[mode]
    elif mode in JOINT:
        revision, run, sha, manifest, size, h = JOINT[mode]
    else:
        revision = SOURCE
        run, sha, manifest, size, h = PINS[mode]
    key = carry.PREFIX + mode + "/network.json"
    p = check_carry.STORE / mode / "network-receipt.json"
    if record:
        pin, files = archives.seal(run, sha, JOB)
    else:
        pin = json.loads(p.read_bytes())
    info = archives.check(pin, JOB)
    require(
        pin["pin"] == {"run": run, "commit": sha, "manifest_sha256": manifest}
        and info["head_sha"] == revision
        and info["files"] == {key: h},
        "unregistered network",
    )
    if raw or fetch or record:
        if not record:
            files = archives.raw(pin, JOB, fetch)
        data = files[key]
        require(len(data) == size and digest(data) == h, "network digest")
        obj = json.loads(data)
        require(
            obj["mode"] == mode
            and obj["schema"] == "sv-carry-loads-1"
            and obj["physical"] is obj["approved"] is False
            and obj["plan"] == carry.protocol(mode),
            "incorrect projection",
        )
    if record:
        if not p.exists():
            with p.open("xb") as target:
                target.write(formatted(pin))
        require(p.read_bytes() == formatted(pin), "different retained receipt")
    return obj if raw or fetch or record else None


def check(mode, record=False, raw=False, fetch=False, solve=False):
    projected = load(mode, record, raw or solve, fetch)
    files = check_carry.load(mode, fetch=fetch, raw=raw)
    summary = check_carry.verify(mode, files)
    if projected is not None:
        require(
            len(projected["membership"]["paths"]) == summary["paths"]
            and len(projected["mapping"]) == summary["nodes"]
            and projected["source"] == summary["source"]
            and set(projected["models"]) == set(carry.MODELS),
            "source disagreement",
        )
    if solve:
        pnl, receipt, info = carry.source(mode, fetch)
        require(
            carry.solve(mode, projected, pnl, info, receipt) == files,
            "reduction changed",
        )
    return summary


def main(record=False, raw=False, fetch=False, solve=False, joint=False, strict=False):
    require(not (joint and strict), "pick one cohort")
    counts = {"higher": 0, "lower": 0, "equal": 0}
    for mode in STRICT if strict else JOINT if joint else PINS:
        result = check(mode, record, raw, fetch, solve)
        for k, value in result["populations"]["data"]["directions"].items():
            counts[k] += value
    print("Layout-specific data wires", sum(counts.values()), counts)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cohort = cli.add_mutually_exclusive_group()
    cohort.add_argument(
        "--strict",
        action="store_true",
        help="check the repeated layouts with strict fill",
    )
    cohort.add_argument(
        "--joint", action="store_true", help="check the repeated isolated layouts"
    )
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    cli.add_argument(
        "--raw", action="store_true", help="open the four local archived Git objects"
    )
    cli.add_argument(
        "--fetch", action="store_true", help="retrieve missing public evidence"
    )
    cli.add_argument(
        "--solve",
        action="store_true",
        help="recompute sparse and exact charge solutions",
    )
    main(**vars(cli.parse_args()))
