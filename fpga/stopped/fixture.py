"""Exercise all host safeguards with conspicuously artificial clocks and data."""

import argparse
import json
from pathlib import Path

from bench.feedback.acquire import settings, waveform
from manufacturing.records import digest, formatted

from . import driver as d
from . import protocol as p


def example(mode="four", rail=True):
    trial = settings(mode, rail)
    # These timing and voltage values belong only to a software fixture.
    trial.update(
        evidence=d.FIXTURE,
        image=d.image(mode),
        packet=p.fw.requests(mode)[6].hex(),
        bit=3,
        requested_ps=1500,
        setup_sha256=digest(b"synthetic source"),
        prediction_sha256=digest(b"synthetic forecast"),
        calibration_sha256=digest(formatted(trial["calibration"])),
    )
    return trial


class Fixture:
    """No descriptor or hardware access. Inject data errors only at the final pair."""

    def __init__(self, plan, *, wrong=(), broken=None):
        p.require(plan["evidence"] == d.FIXTURE, "not an operator")
        self.plan = plan
        self.wrong = wrong
        self.broken = broken
        self.isolated = True
        self.witness = (0, 0, 0)
        self.program = []
        self.calls = 0
        self.fired = 0
        self.rail = plan["calibration"]["energy"] is not None
        mode = plan["layout"]
        for j, packet in enumerate(d.preflight(mode, bytes.fromhex(plan["packet"]))):
            for step, state in p.expected(mode, packet):
                self.program.append((j, step, state))

    def begin(self, plan):
        p.require(self.isolated and plan == self.plan, "bad fixture")
        self.isolated = False
        return "ready_low"

    def conditions(self):
        return {
            "utc": "2026-12-17T10:00:00Z",
            "temperature_c": 35 if self.broken == "drift" else 25,
            "voltage_mv": 1000,
        }

    def reference(self):
        return waveform(2000, False, third=self.broken == "reference")

    def slow(self, count):
        p.require(
            self.calls % 2 == 1 and self.program[self.calls // 2][1].count == count,
            "wrong slow count",
        )
        self.fired += 1
        return "ready_low"

    def pair(self, duration):
        p.require(self.calls == 2 * len(self.program) - 1, "wrong test stage")
        self.fired += 1
        return waveform(duration, self.rail, third=self.broken == "extra")

    def wire(self, tx):
        j, step, state = self.program[self.calls // 2]
        kind = p.ARM if self.calls % 2 == 0 else p.SEAL
        p.require(step.request(kind) == tx, "unexpected fixture request")
        sample = bytearray(state)
        if kind == p.SEAL:
            p.require(self.fired == 1 + self.calls // 2, "edge missing")
            if j == 3 and 32 <= step.op < 48:
                for i, bits in self.wrong:
                    sample[i] ^= bits
            if self.broken == "preflight" and j == 1 and step.op >= 32:
                sample[6] ^= 1
        answer = step.response(kind, *self.witness, bytes(sample))
        if kind == p.SEAL:
            self.witness = step.counts(*self.witness)
        self.calls += 1
        if self.broken == "partial" and self.calls == 3:
            return answer[:20]
        return answer

    def isolate(self):
        self.isolated = True
        return "failed" if self.broken == "isolate" else "isolated"


def rehearsal(out, layout):
    f = example(layout)
    pin = digest(formatted(f))
    unit = Fixture(f, wrong=[(6, 2), (7, 8)])
    result = d.run(f, pin, unit.wire, unit, out)
    p.require(
        result["wrong_bits"] == [7]
        and result["wrong_bytes"] == [6, 7]
        and result["evidence"] == d.FIXTURE
        and result["physical_admission"] is False,
        "loss or evidence changed",
    )
    return {"plan_sha256": pin, **result}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path)
    cli.add_argument("--layout", choices=p.MODES, default="four")
    a = cli.parse_args()
    print(json.dumps(rehearsal(a.out, a.layout), indent=2, sort_keys=True))
