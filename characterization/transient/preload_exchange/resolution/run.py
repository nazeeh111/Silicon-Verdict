"""Run the twelve fixed follow-up transients. One job handles each load scale."""

import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed

from manufacturing.records import digest, formatted, require

from ... import integrity, simulator
from .. import evidence, live, monitor
from . import decks


def observe(tag, entry, job):
    folder = simulator.BASE / "jobs" / tag
    require(not folder.exists(), "fresh simulation needed")
    deck, columns, settings = job
    deck_id = digest(deck.encode())
    limit = {"one": 6800, "half": 12400}[entry[-1]]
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
        messages = {"log": simulator.pack(log.decode("utf-8"))}
        live.store(tag, item)
        live.store(tag + "-solver", messages)
        result = evidence.analyze(
            tag, formatted(item), job, decks.CORNER, entry, deck_id
        )
        monitor.verify_startup(result, formatted(messages))
        evidence.compact_trace(result, entry, decks.CORNER)
        live.store(tag + "-timing", result["summary"])
    except Exception as error:
        files = {
            n: simulator.pack((folder / n).read_text(errors="replace"))
            for n in ("raw.dat", "log")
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
    prepared = decks.prepare(name, fetch)
    request = decks.request(
        name, {k: digest(v[0].encode()) for k, v in prepared.items()}
    )
    require(request["decks"] == expected(name), "different deck hashes")
    live.store("resolution-" + name + "-request", request)
    failures = []
    # The two half-step traces exhausted the output buffer when concurrent.
    for grid in decks.GRIDS:
        with ThreadPoolExecutor(max_workers=1 if grid == "half" else 2) as pool:
            jobs = {
                pool.submit(observe, tag, e, prepared[tag]): tag
                for tag, e in decks.cases(name).items()
                if e[-1] == grid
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


def expected(name):
    raw = (decks.ROOT / "inputs.json").read_bytes()
    stored = json.loads(raw)
    require(
        formatted(stored) == raw
        and set(stored) == {k for s in decks.LOADS for k in decks.cases(s)}
        and len(set(stored.values())) == 12,
        "missing or repeated preregistered input",
    )
    return {t: stored[t] for t in decks.cases(name)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scale", choices=decks.LOADS)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    run(args.scale, args.fetch)
