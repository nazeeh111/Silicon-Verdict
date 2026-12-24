"""Acquire the fixed gate-state comparisons, preserving the voltage files before analysis."""

import argparse
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed

from manufacturing.records import digest, formatted, require

from ... import integrity, simulator
from .. import evidence, live, monitor
from . import forecast as f
from . import taps

FREEZE = "2bb46ca4af7927fb3fe8fcf979ef600fdec59493"
PROOF = "b1af7bc177338694bf9777ed656ac56fb243b67b6d41a070172938df37cee654"


def request(group):
    require(digest(f.FORECAST.read_bytes()) == PROOF, "changed frozen inputs")
    frozen = f.load()
    return {
        "schema": "sv-side-solver-1",
        **evidence.FLAGS,
        "frozen": FREEZE,
        "forecast": PROOF,
        "study": f.LOCK,
        "plan": f.PLAN,
        "set": group,
        "pilot": integrity.PILOT,
        "tools": {k: integrity.VERSIONS[k] for k in integrity.CODE},
        "decks": {
            tag: frozen["cases"][tag]["input_sha256"] for tag in f.entries(group)
        },
    }


def analyze(tag, entry, job, item, solver):
    settings = job[-1]
    require(settings["case"] == entry and set(solver) == {"log", "taps"}, "wrong job")
    args = (entry["ones"], "side", entry["grid"])
    result = evidence.analyze(
        tag, formatted(item), job, entry["corner"], args, digest(job[0].encode())
    )
    monitor.verify_startup(result, formatted(solver))
    evidence.compact_trace(result, args, entry["corner"])
    raw = simulator.unpack(item["observation"]["trace"])
    more = simulator.unpack(solver["taps"])
    result["internal"] = taps.read(raw, more, settings, result["summary"])
    return result


def observe(tag, entry, job):
    folder = simulator.BASE / "jobs" / tag
    require(not folder.exists(), "fresh simulation needed")
    deck, columns, settings = job
    deck_id = digest(deck.encode())
    limit = 4600
    print("Begin", tag, deck_id, flush=True)
    try:
        _, raw = simulator.simulate(tag, deck, columns, timeout=limit)
        log = (folder / "log").read_bytes()
        item = {
            **evidence.FLAGS,
            "schema": "sv-preload-transient-1",
            "settings": settings,
            "observation": raw,
            "log_sha256": digest(log),
        }
        live.store(tag, item)
        messages = {
            "log": simulator.pack(log.decode("utf-8")),
            "taps": simulator.pack((folder / "taps.dat").read_text(encoding="ascii")),
        }
        live.store(tag + "-solver", messages)
        result = analyze(tag, entry, job, item, messages)
        live.store(tag + "-timing", result)
    except Exception as error:
        files = {
            n: simulator.pack((folder / n).read_text(errors="replace"))
            for n in ("raw.dat", "taps.dat", "log")
            if (folder / n).is_file()
        }
        if isinstance(error, subprocess.TimeoutExpired) and error.output:
            output = error.output
            if isinstance(output, bytes):
                output = output.decode(errors="replace")
            files["partial_log"] = simulator.pack(output)
        live.store(
            tag + "-failure",
            {
                **evidence.FLAGS,
                "files": files,
                "deck": deck_id,
                "name": tag,
                "failure": type(error).__name__,
                "message": str(error)[:4000],
            },
        )
        raise
    r = result["summary"]
    print(
        "Read",
        tag,
        r["rows"],
        [t["last_delay_fs"] for t in r["endpoints"].values()],
        "fallback",
        bool(result["solver_messages"]),
        flush=True,
    )


def run(name, fetch):
    integrity.versions(simulator.tools())
    evidence.calibrate((simulator.OUT / "pilot.json").read_bytes())
    control = request(name)
    cut, parents = f.setup(fetch)
    prepared = f.prepare(name, cut, parents)
    f.check_group(name, prepared)
    live.store("side-" + name + "-request", control)
    failures = []
    cases = f.entries(name)
    with ThreadPoolExecutor(max_workers=2) as pool:
        # Run both states of a pair together. Keep the whole fixed matrix even
        # if one comparison fails validation.
        for n in range(0, len(cases), 2):
            tags = list(cases)[n : n + 2]
            jobs = {
                pool.submit(observe, tag, cases[tag], prepared[tag]): tag
                for tag in tags
            }
            for future in as_completed(jobs):
                err = future.exception()
                if err is not None:
                    print(
                        "Failed",
                        jobs[future],
                        type(err).__name__,
                        str(err)[:600],
                        flush=True,
                    )
                    failures.append(jobs[future])
    require(not failures, "rejected traces " + ",".join(failures))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("group", choices=f.JOBS)
    cli.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    run(args.group, args.fetch)
