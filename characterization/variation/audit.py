"""Recover the failed draws and compare every raw time sample across two clean runs."""

import argparse
import json

from characterization import library
from characterization.transient import integrity, simulator
from manufacturing.records import REPOSITORY, digest, formatted, require, tree

from . import spice, twins

BOOK = spice.HERE / "records" / "generator.json"
PIN = "e78a73180e2bfb8142918f73bc4e3e16760e389c44ec003b764648c54df1ee82"
FIRST = "9d46048b3a445ae35e04671cdafbbd7512cd9ffa"
START = "400d2b66b2e6e944a1680b462f577b1d2f746608"
SUCCESS = "9fd83522b9814b325a3ef4eded4d7417f51eddcf"
LOCKS = {
    "option": (
        "50063438791",
        "0974f9b81d5af692481f4275553623bfd32eaf6c",
        FIRST,
        "failure",
    ),
    "startup": (
        "50064251923",
        "a184797994765eb9419ae58fc9b831b89c34857d",
        START,
        "failure",
    ),
    "both": (
        "50065309730",
        "cf2758021c535f23a352a51cb0fcd6ba9e080127",
        SUCCESS,
        "success",
    ),
    "repeat": (
        "50065698736",
        "98811485aaacbc503adc3ba7bdd74c493e27241d",
        SUCCESS,
        "success",
    ),
}


def retrace(variant, rows):
    groups = {}
    for mode in spice.CORNERS:
        case, cols = twins.deck(mode)
        entries = []
        for i, seed in enumerate(twins.SEEDS):
            name = f"twins-{mode}-{i}"
            body = rows.pop(name + ".json")
            trace = json.loads(body)
            require(formatted(trace) == body, "noncanonical trace")
            v = spice.replay(trace, case, cols, seed, prepared=variant == "startup")
            entries.append(
                {
                    "run": name,
                    "seed": seed,
                    "delays_fs": twins.score(v),
                    "wave_hash": digest(simulator.unpack(trace["wave"]).encode()),
                    "trace": digest(body),
                }
            )
        groups[mode] = entries
    return groups


def pull(key, fetch):
    run, commit, head, status = LOCKS[key]
    files = tree(commit, fetch)
    files.pop("README.md")
    raw = files.pop("manifest.json")
    manifest = json.loads(raw)
    require(
        manifest["conclusion"] == status
        and manifest["head_sha"] == head
        and manifest["html_url"] == f"{REPOSITORY}/actions/runs/{run}"
        and manifest["path"] == ".github/workflows/reproduce.yml"
        and manifest["run_attempt"] == 1
        and manifest["files"] == {k: digest(v) for k, v in files.items()}
        and len(manifest["artifacts"]) == 1
        and manifest["artifacts"][0]["name"] == "audit-" + twins.STAGE + "-" + head,
        "wrong run or evidence",
    )
    receipt = {
        "pin": {"run": run, "commit": commit, "manifest_sha256": digest(raw)},
        "manifest": manifest,
        "physical": False,
        "approved": False,
    }
    links = integrity.bind(receipt)
    remaining = {k: files[integrity.PREFIX + k] for k in links if k != "pilot.json"}
    reports = {"record": receipt}
    if key != "option":
        cases = retrace(key, remaining)
        reports["observations"] = cases
        if status == "success":
            report = json.loads(remaining.pop(twins.INITIAL))
            integrity.versions(report["tools"])
            require(
                report["physical"] is report["approved"] is False
                and report["plan"] == digest((spice.HERE / "control.md").read_bytes())
                and formatted(report["runs"]) == formatted(twins.classify(cases)),
                "changed interpretation",
            )
            reports.update(models=report["models"], tools=report["tools"])
    require(not remaining, "unexpected extra observation")
    print(key, status, run, len(links), "files", flush=True)
    return reports


def validate(doc):
    require(set(doc) == set(LOCKS), "study membership")
    for name, (run, commit, head, status) in LOCKS.items():
        receipt = doc[name]["record"]
        manifest = receipt["manifest"]
        require(
            manifest["head_sha"] == head
            and receipt["pin"]["run"] == run
            and receipt["pin"]["commit"] == commit
            and manifest["conclusion"] == status
            and receipt["physical"] is receipt["approved"] is False,
            "wrong campaign",
        )
        files = integrity.bind(receipt)
        if name == "option":
            require(
                set(files) == {"pilot.json"} and "observations" not in doc[name],
                "unretained data",
            )
            continue
        cases = doc[name]["observations"]
        require(set(cases) == set(spice.CORNERS), "missing conditions")
        for mode, panel in cases.items():
            require(len(panel) == 4, "draw census")
            for j, sample in enumerate(panel):
                identity = f"twins-{mode}-{j}"
                require(
                    sample["run"] == identity
                    and sample["trace"] == files[identity + ".json"]
                    and sample["seed"] == twins.SEEDS[j]
                    and len(sample["delays_fs"]) == 4
                    and all(
                        len(v) == 2
                        and all(type(x) is int and 0 < x < 1000000 for x in v)
                        for v in sample["delays_fs"]
                    ),
                    "reassigned observation",
                )
        if name == "startup":
            require(
                all(
                    (panel[0]["wave_hash"] == panel[-1]["wave_hash"])
                    == (m in ("nominal", "default"))
                    for m, panel in cases.items()
                ),
                "changed negative control",
            )
            continue
        integrity.versions(doc[name]["tools"])
        require(set(doc[name]["models"]) == set(spice.FILES), "model family")
        require(
            all(g["conditions_met"] for g in twins.classify(cases).values()),
            "generator failure",
        )
    first, second = (doc[k] for k in ("both", "repeat"))
    require(
        first["tools"] == second["tools"] and first["models"] == second["models"],
        "model drift",
    )
    rows = first["observations"]
    for name, items in rows.items():
        for x, y in zip(items, second["observations"][name], strict=True):
            require(
                x["wave_hash"] == y["wave_hash"] and x["delays_fs"] == y["delays_fs"],
                "cross-run disagreement",
            )
    return {
        k: {a: v[a] for a in ("unique_vectors", "spreads_fs")}
        for k, v in twins.classify(rows).items()
    }


def read():
    body = BOOK.read_bytes()
    require(PIN is not None and digest(body) == PIN, "changed control inventory")
    result = json.loads(body)
    validate(result)
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    if args.record or args.fetch or args.raw:
        library.verify(args.fetch)
        value = {k: pull(k, args.fetch) for k in LOCKS}
        result = validate(value)
        body = formatted(value)
        if args.record:
            require(PIN is None, "control file sealed")
            BOOK.parent.mkdir(exist_ok=True)
            with BOOK.open("xb") as h:
                h.write(body)
        require(BOOK.read_bytes() == body, "diverged from raw transcripts")
    else:
        result = validate(read())
    print("Verified two separate executions", result)
    print("CONTROL LOCK", digest(BOOK.read_bytes()))


if __name__ == "__main__":
    main()
