"""A synthetic six-device exercise. It is independent of every hardware result."""

from ..model import dumps, require, sha
from . import archive, cohort, fixture, plan


class Artificial(fixture.Fixture):
    def environment(self):
        return self.f["voltage_mv"], self.f["temperature_c"], "2026-12-14T06:00:00Z"

    def errors(self, event):
        if event[0] != "sample":
            return {}
        # On virtual devices 2, 4 and 6 the hot condition switches winners.
        invert = (
            self.f["condition_id"] == "hot" and int(self.f["device_id"][-1]) % 2 == 0
        )
        orientation = (event[1] == "compiler-target") ^ invert
        limits = [2050, 2050, 1300, 1300] if orientation else [1300, 1300, 2050, 2050]
        case = self.f["profile"]["arms"][event[1]]
        return {
            k: 1 << case["bit"]
            for k, w in zip(case["lanes"], limits, strict=True)
            if event[-1] < w
        }


def row(i, condition):
    cfg = fixture.settings("base", False, ["compiler-draw0", "compiler-target"])
    cfg.update(
        run_id=f"demo{i}-{condition}",
        condition_id=condition,
        device_id="virtual" + str(i),
        temperature_c=60 if condition == "hot" else 25,
        repeats=2,
        seed=800 * i + int(condition == "hot"),
        sweep_ps=[1200, 1500, 1800, 2100],
    )
    return cfg


def prepare(root):
    root.mkdir(parents=True, exist_ok=False)
    for i in range(1, 7):
        for condition in ("nominal", "hot"):
            cfg = row(i, condition)
            lock, procedure = cohort.inputs(root, cfg["run_id"])
            lock.parent.mkdir(parents=True)
            procedure.write_bytes(
                b"Synthetic device and temperature comparisons. No hardware.\n"
            )
            lock.write_bytes(archive.line(plan.build(cfg, procedure.read_bytes())))
    return cohort.freeze(root)


def exercise(root, pin):
    data, plans = cohort.roster(root, pin)
    runs = {}
    for key, f in plans.items():
        target = cohort.data_path(root, key)
        if key == "demo6-hot":
            runs[key] = {"kind": "absent", "reason": "fixture_absent"}
            continue
        args = (*cohort.inputs(root, key), data["plans"][key], target)
        model = Artificial(f)
        if key == "demo5-nominal":
            model.trace = lambda event: fixture.waveform(event[3], False, third=True)
            try:
                archive.collect(model, *args)
            except ValueError as err:
                require("two clock pulses" in str(err), "unexpected failure")
                runs[key] = {
                    "kind": "interrupted",
                    "reason": "third_edge",
                    "inventory": cohort.interrupted(target),
                }
                continue
            raise AssertionError("fault missed")
        result = archive.collect(model, *args)
        runs[key] = {"kind": "complete", "end": result["final_digest"]}
    path = root / "outcomes.json"
    with path.open("xb") as out:
        out.write(
            archive.line(
                {"schema": "sv-registered-outcomes-1", "roster": pin, "results": runs}
            )
        )
    return sha(path)


def demo(root):
    pin = prepare(root)
    end = exercise(root, pin)
    report = cohort.score(root, pin, end)
    require(
        report["source"] == plan.EXAMPLE
        and report["runs"] == 12
        and report["complete"] == 10
        and len(report["rows"]) == 24
        and all(
            r["outcomes"] == {"same": 2, "switches": 2, "unresolved": 2}
            for r in report["within_device"]
        ),
        "incorrect rehearsal",
    )
    (root / "roster.sha256").write_text(pin + "\n")
    (root / "outcomes.sha256").write_text(end + "\n")
    (root / "report.json").write_text(dumps(report) + "\n")
    print("Artificial campaign only. Registered", pin)
    print("Recorded", end)
    print("6 virtual devices, 2 conditions, 10 complete runs, 1 absent, 1 failed.")
    return report
