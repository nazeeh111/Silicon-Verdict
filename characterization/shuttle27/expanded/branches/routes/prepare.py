"""Rebuild exactly the three forced survivors using the original eight blocks."""

import argparse
import json
from pathlib import Path

from manufacturing.records import digest, formatted, require

from ... import native, panel
from ...relocation import carrier
from .. import assemble, menu, place, trial
from . import policies as p

CERT = "79dc53d77ebf25d5d8129ddc942ac088975bae954c78db1ed5d807d92f732ad7"
REV = "72456985ae1cd0be597df03b0b650fdac1f61d61"
PLAN = "376bb16cf2fcf91c185cb2d853a6a3c23cfc99b89eea143d69edba2c9f9ecf42"
CONFIG = p.HERE / "assemblies.json"
CASES = {
    "only_upper_route": (420, 484, 544, 608, 800, 864, 307, 371),
    "only_new_lower_route": (293, 357, 544, 608, 800, 864, 674, 738),
    "only_preferred": (420, 484, 544, 608, 800, 864, 690, 754),
}


def selected():
    proposal = p.OUTPUT.read_bytes()
    require(
        digest(proposal) == CERT
        and digest((p.HERE / "bench-plan.md").read_bytes()) == PLAN,
        "changed trial",
    )
    table = json.loads(proposal)
    examples = table["examples"]
    require(
        {k for k, v in examples.items() if len(v["lost"]) == 14} == CASES.keys(),
        "different limits",
    )
    routes = tuple(map(tuple, table["optimum"]["routes"]))
    free = place.free_grid()
    for key, codes in CASES.items():
        test = examples[key]
        answer = p.panels(free, test["lost"], routes)
        require(
            answer == test["three_routes"]
            and answer["assignments_left"] == 1
            and tuple(answer["choice"]["addresses"]) == codes,
            "forced selection",
        )
        survivors = [r for r in routes if p.panels(free, test["lost"], (r,))["panels"]]
        require(survivors == [tuple(a // 32 for a in codes[::2])], "ambiguous route")
    failed = p.panels(free, examples["all_blocked"]["lost"], p.TUPLES)
    require(
        not failed["panels"] and failed["choice"] is None,
        "unexpected all-blocked survivor",
    )
    return examples


def original(fetch):
    raw = (place.ROOT / "assembly.json").read_bytes()
    require(
        digest(raw) == trial.INPUTS and p.ADDRESSES == trial.CODES,
        "different preferred assembly",
    )
    prior = json.loads(raw)
    base, _ = assemble.macros(p.ADDRESSES, fetch)
    extra, first, second = carrier.expectations()
    base.update(extra)
    base.update(assemble.control_inputs(p.ADDRESSES))
    base["rom.vmem"] = "".join(f"{i ^ 165:02x}\n" for i in range(256)).encode("ascii")
    base["testbench.sv"] = carrier.bench()
    require(
        {k: digest(v) for k, v in base.items()} == prior["files"]
        and tuple(row["address"] for row in prior["modules"]) == p.ADDRESSES
        and prior["templates"] == panel.s.PIN
        and prior["reference"] == digest(first)
        and prior["preload"] == digest(second),
        "source identity",
    )
    return base, prior, {"reference": first, "relocated": second}


def rename(base, old, new):
    a, b = (f"trial{v}".encode() for v in (old, new))
    require(a in base and b not in base and old != new, "not an isolated change")
    after = base.replace(a, b)
    require(after.replace(b, a) == base, "nonreversible macro change")
    return after


def controls(base, addresses):
    # The selector error itself is requested by the original vector.
    # Only its human-readable diagnostic contains an address literal.
    old = b"expected=420 observed=421"
    current = addresses[0]
    new = f"expected={current} observed={current + 1}".encode()
    require(base.count(old) == 1 and (new == old or new not in base), "error label")
    result = base.replace(old, new)
    require(result.replace(new, old) == base, "changed bench")
    return result


def one(root, tt, key, example, base, prior):
    codes = CASES[key]
    lost = set(example["lost"])
    available = {xy for xy in place.free_grid() if place.grid.address(xy) not in lost}
    sites = sorted(menu.coverage(codes, available))
    require(
        sites == example["three_routes"]["choice"]["sites"]
        and not lost.intersection(sites),
        "unavailable site",
    )
    files = base.copy()
    moved = []
    for name, old, new in zip(panel.MODES, p.ADDRESSES, codes, strict=True):
        if old == new:
            continue
        for prefix in ("gate-", "rtl-"):
            file = prefix + name + ".v"
            files[file] = rename(base[file], old, new)
        moved.append(name)
    require(len(moved) == 2, "changed modules")
    files["testbench.sv"] = controls(base["testbench.sv"], codes)
    wiring = assemble.control_inputs(codes)
    files.update(wiring)
    assemble.write(root, files)
    data = assemble.realize(tt, root, codes, available, wiring)
    result = {
        **place.HOLD,
        "name": key,
        "moved": moved,
        "addresses": list(codes),
        "lost": sorted(lost),
        "sites": sites,
        "templates": data,
        "files": {k: digest(v) for k, v in files.items()},
        "reference": prior["reference"],
        "preload": prior["preload"],
    }
    require(
        all((root / k).read_bytes() == v for k, v in files.items()),
        "unexpected source change",
    )
    with (root / "assembly.json").open("xb") as fp:
        fp.write(formatted(result))
    print("Placed", key, digest(formatted(result)), list(codes), flush=True)
    return result


def build(root, fetch=False):
    examples = selected()
    tt = native.tool(fetch)
    assemble.validate_source(tt, place.free_grid())
    original_files, prior, streams = original(fetch)
    root.mkdir(parents=True, exist_ok=False)
    rows = {
        key: one(root / key, tt, key, examples[key], original_files, prior)
        for key in CASES
    }
    result = {
        **place.HOLD,
        "certificate": CERT,
        "registration": REV,
        "plan": PLAN,
        "prior": trial.INPUTS,
        "source_pin": panel.s.PIN,
        "cases": rows,
    }
    payload = formatted(result)
    with (root / "inputs.json").open("xb") as fp:
        fp.write(payload)
    if CONFIG.exists():
        require(CONFIG.read_bytes() == payload, "assembly mismatch")
    print("All three placement hashes", digest(payload), flush=True)
    return result, streams


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    cli.add_argument("--fetch", action="store_true")
    arg = cli.parse_args()
    build(arg.directory, arg.fetch)
