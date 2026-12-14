"""Rebuild all shared commands, preserving pin values even for identical paths."""

import gzip
import json
from argparse import ArgumentParser
from pathlib import Path

from asic.deployment import conditional, panel, shared, targets
from asic.recurrence import expand, paths, replay
from characterization.library import verify
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, require

HERE = Path(__file__).resolve().parent
FILE = HERE / "paths.json.gz"
SPEC = HERE / "plan.md"
PLAN = "6d7c2ec3560446d2723f88c9f0956387f65fd74c15397c5d58a815980a85e83a"
PIN = "83bfddcbea82e64984f3fcd1dc9044bbcbc92a9ff99422eede3daf8e5c6100c6"


def encoded(value):
    return (
        json.dumps(value, separators=(",", ":"), sort_keys=True, allow_nan=False) + "\n"
    ).encode()


def name(arm, bit, word):
    return f"{arm}-{bit}-{word:04x}"


def generate(fetch=False):
    """Convert the frozen finite frame into path records and hashes of exact assignments."""
    verify(fetch)
    book = targets.check()
    raw = gzip.decompress(shared.FRAME.read_bytes())
    require(digest(raw) == book["population"], "original frame")
    frame = json.loads(raw)
    result = {}
    registry = {k: {} for k in panel.SIDES}
    sources = {k: shared.network(k, fetch) for k in panel.SIDES}
    for arm in panel.ARMS:
        entry = book["arms"][arm]
        coeff = entry["coefficients"]
        rows = {(v["bit"], v["word"]): v for v in frame[arm]}
        lanes = {s: shared.copies(arm, s) for s in panel.SIDES}
        models = []
        for s in panel.SIDES:
            net, tables, controls = sources[s]
            require(controls == book["controls_fs"][s], "controls")
            for lane in lanes[s]:
                models.append(paths.bank(net, tables, lane, tuple(coeff)))
        index = 0
        for bit in range(8):
            for mask, group in paths.groups([model[bit][0] for model in models]):
                for word in expand.indices(mask):
                    lbl = name(arm, bit, word)
                    r = rows.pop((bit, word))
                    require(r["class"] == index, "changed ordering")
                    selected = {}
                    for n, side in enumerate(panel.SIDES):
                        net, _, controls = sources[side]
                        desc = paths.describe_group(
                            net,
                            lanes[side],
                            bit,
                            mask,
                            group[n * 4 : n * 4 + 4],
                            controls,
                            word,
                            coeff,
                        )
                        require(
                            [desc["sdf_control_fs"], desc["sdf_pair_fs"]]
                            == r["individual"][n],
                            "SDF intervals",
                        )
                        ids = []
                        for circuit in desc["paths"]:
                            key = digest(encoded(circuit))
                            require(
                                registry[side].setdefault(key, circuit) == circuit,
                                "hash collision",
                            )
                            ids.append(key)
                        selected[side] = ids
                    require(lbl not in result, "repeated stimulus")
                    result[lbl] = {
                        "arm": arm,
                        "bit": bit,
                        "word": word,
                        "group": index,
                        "paths": selected,
                    }
                index += 1
            print(
                arm,
                bit,
                index,
                len(result),
                *[len(v) for v in registry.values()],
                flush=True,
            )
        require(not rows and index == entry["classes"], "frame coverage")
    for tag, row in targets.selected(book).items():
        ref = result[name(tag.split("-")[0], row["bit"], row["word"])]
        for side in panel.SIDES:
            for key, route in zip(ref["paths"][side], row["paths"][side], strict=True):
                # Live SDF pairs are tuples. The frozen JSON stores ordered arrays.
                require(
                    key == digest(encoded(route))
                    and encoded(registry[side][key]) == encoded(route),
                    "missing pilot path",
                )
    return encoded(
        {
            "schema": "sv-path-census-1",
            "physical": False,
            "approved": False,
            "pilot": conditional.PIN,
            "frame": book["population"],
            "selection": shared.PIN,
            "gds": book["gds"],
            "controls": book["controls_fs"],
            "plan": PLAN,
            "paths": registry,
            "tasks": result,
        }
    )


def read():
    require(digest(SPEC.read_bytes()) == PLAN, "different plan")
    buf = gzip.decompress(FILE.read_bytes())
    require(digest(buf) == PIN, "changed paths")
    data = json.loads(buf)
    original = shared.check()
    require(
        data["physical"] is data["approved"] is False
        and data["plan"] == PLAN
        and data["selection"] == shared.PIN
        and data["frame"] == original["population"]
        and data["pilot"] == conditional.PIN
        and data["controls"] == original["controls_fs"]
        and data["gds"] == original["gds"]
        and len(data["tasks"]) == 4265,
        "inputs",
    )
    return data


def batches(data, side, c):
    """Group only byte-identical Tcl scripts for one assignment and library."""
    require(side in panel.SIDES and c in CORNERS, "assignment")
    jobs = {}
    members = {}
    for key, row in sorted(data["paths"][side].items()):
        require(digest(encoded(row)) == key, "unexpected record")
        text = replay.command(row, c)
        k = digest(text.encode())
        require(jobs.setdefault(k, (row, text))[1] == text, "different case analysis")
        members.setdefault(k, []).append(key)
    return jobs, members


def calls(data):
    indexes = {s: {} for s in panel.SIDES}
    for side in panel.SIDES:
        for c in CORNERS:
            jobs, owners = batches(data, side, c)
            indexes[side][c] = {
                k: request for request, paths_for in owners.items() for k in paths_for
            }
            require(len(indexes[side][c]) == len(data["paths"][side]), "call inventory")
            print(side, c, len(jobs), "distinct scripts", flush=True)
    return indexes


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--issue", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--raw", action="store_true")
    args = cli.parse_args()
    if args.issue:
        require(PIN is None and digest(SPEC.read_bytes()) == PLAN, "sealed plan")
        body = generate(args.fetch)
        with FILE.open("xb") as f:
            f.write(gzip.compress(body, compresslevel=6, mtime=0))
        print("PATHS", digest(body), len(body), flush=True)
        calls(json.loads(body))
    else:
        inp = read()
        if args.raw or args.fetch:
            require(
                generate(args.fetch) == gzip.decompress(FILE.read_bytes()),
                "different reconstructed population",
            )
        calls(inp)
