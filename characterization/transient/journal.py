"""Keep an inert inventory even when a transient job cannot finish."""

import json
import re
import subprocess
import threading
from contextlib import contextmanager

from manufacturing.records import digest, formatted, require

from . import simulator


def reason(error):
    if isinstance(error, (subprocess.TimeoutExpired, TimeoutError)):
        return "solver_timeout"
    if isinstance(error, (KeyboardInterrupt, SystemExit)):
        return "interrupted"
    if isinstance(error, FileNotFoundError):
        return "missing_input"
    if isinstance(error, ValueError):
        msg = str(error)
        return (
            "solver_diagnostic"
            if ("startup" in msg or "solver" in msg or "simulator" in msg)
            else "check_failed"
        )
    return "execution_error"


class Journal:
    """Snapshot known requests before dispatch. Never convert partial work to scores."""

    def __init__(self, study, identities, root=None, adaptive=False):
        self.home = simulator.OUT if root is None else root
        self.home.mkdir(parents=True, exist_ok=True)
        self.path = self.home.parent / ("state-" + study + ".json")
        self.lock = threading.Lock()
        self.data = {
            "schema": "sv-transient-progress-1",
            "study": study,
            "physical": False,
            "approved": False,
            "decision": "withheld",
            "adaptive": adaptive,
            "schedule_complete": False,
            "calls": {},
            "groups": [],
        }
        self.schedule(identities)

    def save(self):
        tmp = self.path.with_suffix(".new")
        tmp.write_bytes(formatted(self.data))
        tmp.replace(self.path)

    def schedule(self, group):
        names = list(group)
        with self.lock:
            calls = self.data["calls"]
            require(
                names
                and len(set(names)) == len(names)
                and all(
                    re.fullmatch(r"[a-z0-9-]+", x) and x not in calls for x in names
                ),
                "bad planned trace",
            )
            self.data["groups"].append(names)
            for key in names:
                calls[key] = {"state": "pending"}
            self.save()

    def transition(self, name, prior, after, **details):
        with self.lock:
            record = self.data["calls"][name]
            require(record["state"] == prior, "invalid trial state")
            f = self.home / (name + ".json")
            if f.exists():
                record["sha256"] = digest(f.read_bytes())
            if after == "scored":
                require("sha256" in record, "no retained trial")
            record.update(state=after, **details)
            self.save()

    @contextmanager
    def call(self, name):
        self.transition(name, "pending", "running")
        try:
            yield
            self.transition(name, "running", "scored")
        except BaseException as error:
            self.transition(name, "running", "failed", reason=reason(error))
            raise

    def complete(self):
        with self.lock:
            require(
                all(v["state"] == "scored" for v in self.data["calls"].values()),
                "incomplete transient study",
            )
            self.data["schedule_complete"] = True
            self.save()


def interrupted(body):
    """Describe the last durable update, allowing for a killed runner."""
    require(
        body["schema"] == "sv-transient-progress-1"
        and body["physical"] is body["approved"] is False
        and body["decision"] == "withheld",
        "untrusted partial result",
    )
    planned = [name for g in body["groups"] for name in g]
    require(
        len(planned) == len(set(planned)) and set(planned) == body["calls"].keys(),
        "missing planned calls",
    )
    output = {}
    for key in planned:
        record = body["calls"][key]
        state = record["state"]
        require(state in ("pending", "running", "failed", "scored"), "trial state")
        if state == "scored":
            require(re.fullmatch("[0-9a-f]{64}", record["sha256"]), "trace digest")
        output[key] = {
            **record,
            "disposition": {
                "pending": "never_started",
                "running": "interrupted_or_unknown",
                "scored": "retained_without_panel_score",
                "failed": record.get("reason"),
            }[state],
        }
        require(output[key]["disposition"], "unexplained failure")
    return {
        "physical": False,
        "approved": False,
        "decision": "withheld",
        "later_adaptive_requests": "unknown"
        if body["adaptive"] and not body["schedule_complete"]
        else "none",
        "calls": output,
    }


def publish(root=simulator.OUT):
    for f in sorted(root.parent.glob("state-*.json")):
        obj = json.loads(f.read_bytes())
        table = interrupted(obj)
        for k, r in table["calls"].items():
            if "sha256" in r:
                require(
                    r["sha256"] == digest((root / (k + ".json")).read_bytes()),
                    "partial trace identity",
                )
        with (root / ("partial-" + obj["study"] + ".json")).open("xb") as out:
            out.write(formatted({"snapshot": obj, "inventory": table}))


if __name__ == "__main__":
    publish()
