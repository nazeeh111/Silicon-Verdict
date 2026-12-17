"""Artificial signals and errors to exercise the procedure. No hardware access."""

from ..feedback.acquire import settings
from ..fourpair import roster
from ..fourway import catalog, fixture
from ..model import require
from . import capture, cohort, plan

PROCEDURE = b"All samples and responses are artificial. Test only the software.\n"


def config(mode, energy=True):
    f = settings(mode, energy)
    f.update(
        selected=plan.probes(),
        run_id="virtual-" + mode,
        seed=93,
        repeats=2,
        sweep_ps=list(range(1100, 3000, 200)),
    )
    return f


def prepare(root, energy=True):
    root.mkdir(parents=True, exist_ok=False)
    for mode in catalog.LAYOUTS:
        f = config(mode, energy)
        lock, procedure = roster.paths(root, f["run_id"])
        lock.parent.mkdir(parents=True)
        procedure.write_bytes(PROCEDURE)
        roster.write(lock, plan.build(f, PROCEDURE))
    return cohort.freeze(root, 1931)


class Adapter(fixture.Adapter):
    def slow(self, enabled, operation, value):
        if not enabled:
            self.private = None
        if enabled and operation == 19:
            require(self.preload is not None and value == 1, "wrong private value")
            self.private = value
            return
        super().slow(enabled, operation, value)

    def read(self, i):
        if i == 3:
            if self.fast:
                self.reads += 1
            require(self.private == 1, "no monitor write")
            return capture.RING[self.counter] ^ int(
                self.rig.error == "monitor" and self.fast
            )
        start = super().read(i)
        if not self.fast or not 6 <= i < 14 or self.event[0] != "sample":
            return start
        # The final probe is intentionally all-pass, yet other probes bracket
        # all suite maxima. One method has a separate off-target byte error.
        _, key, _, period = self.event
        arm = self.rig.book["profile"]["arms"][key]
        name = self.rig.names[i - 6]
        order = (
            ["signed", "direct", "skew", "binary"]
            if self.rig.layout == "four"
            else ["binary", "signed", "direct", "skew"]
        )
        ideal = arm["r"]
        if key != self.rig.book["selected"][-1]:
            if period < 1300 + 400 * order.index(name):
                ideal ^= 1 << arm["bit"]
            if name == "binary" and period < 2900:
                ideal ^= 1 << ((arm["bit"] + 1) % 8)
        return ideal


class Rig(fixture.Fixture):
    def __init__(self, study, slot, error=None):
        super().__init__(study, error)
        self.slot = slot

    def environment(self):
        return 1000, 25, f"2026-12-16T00:0{self.slot}:00Z"

    def adapter(self, event):
        _, self.mask = plan.inputs(self.book, event)
        return Adapter(self, event)


def acquire(root, pin):
    document, studies = cohort.reopen(root, pin)
    require(document["source"] == plan.EXAMPLE, "fixture only")
    for index, key in enumerate(document["blocks"][0]["sequence"]):
        rig = Rig(studies[key], index)
        capture.collect(
            rig, *roster.paths(root, key), document["plans"][key], root / "raw" / key
        )


def demo(root):
    pin = prepare(root)
    acquire(root, pin)
    end = cohort.close(root, pin)
    report = cohort.compare(root, pin, end)
    require(
        report["source"] == plan.EXAMPLE
        and not report["physical_admission"]
        and report["run_counts"] == {"complete": 2},
        "wrong evidence class",
    )
    entry = report["comparisons"][0]
    require(
        entry["bit"]["joint"]["strict_reversal_counts"] == [3]
        and entry["bit"]["joint"]["winner_change"] == ["switch"]
        and entry["byte"]["joint"]["winner_change"] == ["same"],
        "wrong exercise outcomes",
    )
    receipt = roster.write(root / "result.json", report)
    return {
        "schema": "sv-private-fixture-1",
        "physical": False,
        "roster": pin,
        "outcomes": end,
        "result": receipt,
    }
