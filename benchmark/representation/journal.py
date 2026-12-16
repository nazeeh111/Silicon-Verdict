"""Save FPGA progress after every step, including a failed call."""

import json
from unittest.mock import patch

import frame as f

# isort: split
import engine
import signals

ACTIONS = ("yosys.log", *(f"route-{s}.log" for s in signals.SEEDS))


def status(job):
    return "attempts_" + "_".join(job) + ".json"


def save(path, content):
    draft = path.with_suffix(".partial")
    draft.write_bytes(content)
    draft.replace(path)


def pending(job):
    return {
        "task": job[0],
        "method": job[1],
        "physical": False,
        "approved": False,
        "actions": {name: "pending" for name in ACTIONS},
        "state": "pending",
        "source": f.hashfile(f.BOOK),
    }


def preserve(jobs, pool, execute=engine.execute):
    target = f.PROJECT
    original = target.circuits.screen.run
    rows = {job: pending(job) for job in jobs}

    def stamp(job):
        save(target.OUT / status(job), f.encoded(rows[job]))

    def snapshot(job):
        location = target.circuits.OUT / job[0] / job[1]
        actual = {
            k: (location / k).read_text(errors="replace")
            for k in sorted(signals.SOURCES)
            if (location / k).is_file()
        }
        body = signals.encode(*job, actual)
        save(target.OUT / signals.name(*job), body)
        rows[job]["raw_sha256"] = f.sha(body)
        stamp(job)

    def command(cmd, folder, log):
        job = folder.parent.name, folder.name
        state = rows[job]["actions"]
        f.require(
            log in ACTIONS
            and state[log] == "pending"
            and all(state[k] == "returned" for k in ACTIONS[: ACTIONS.index(log)]),
            "unexpected command",
        )
        state[log] = "started"
        stamp(job)
        try:
            value = original(cmd, folder, log)
        except BaseException:
            state[log] = "failed"
            snapshot(job)
            raise
        state[log] = "returned"
        snapshot(job)
        return value

    def covered(job):
        rows[job]["state"] = "started"
        stamp(job)
        try:
            response = execute(job)
            rows[job]["state"] = "completed" if response["success"] else "failed"
            return response
        finally:
            snapshot(job)

    for job in jobs:
        stamp(job)
    with patch.object(target.circuits.screen, "run", command):
        return list(pool.map(covered, jobs))


def check(job, ledger, blob):
    expect = pending(job)
    expect.update(
        state="completed",
        raw_sha256=f.sha(blob),
        actions={k: "returned" for k in ACTIONS},
    )
    f.require(json.loads(ledger) == expect, "incomplete FPGA attempt history")
