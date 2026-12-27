"""Small synthetic instrument with planted failures. No trace is a board or chip measurement."""

import argparse
import json
from pathlib import Path

from bench.model import digest, require

from . import collect, read, scope
from . import protocol as p


def settings(mode="carrytile", energy=True, sample_count=1):
    return {
        "source": p.SIM,
        "layout": mode,
        "corner": "tt",
        "carrier_id": "simulator",
        "lab_id": "fixture",
        "device_id": "test_dut",
        "condition_id": "artificial",
        "lot_id": "test_only",
        "run_id": "stopped_demo",
        "voltage_mv": 1000,
        "tolerance_mv": 20,
        "temperature_c": 25,
        "tolerance_c": 2,
        "registered_utc": "2026-01-01T00:00:00Z",
        "scan_settle_ps": 1000,
        "scan_hold_ps": 1000,
        "sweep_ps": [40000, 47000, 53000, 60000],
        "guard_ps": 125000,
        "seed": 7851,
        "repeats": 2,
        "sample_count": sample_count,
        "calibration": {
            "id": "synthetic",
            "valid_from": "2025-12-30T00:00:00Z",
            "valid_until": "2026-01-03T00:00:00Z",
            "min_period_ps": 30000,
            "min_high_ps": 5000,
            "min_low_ps": 5000,
            "low_max_mv": 200,
            "high_min_mv": 800,
            "threshold_mv": 500,
            "u_clock_mv": 25,
            "min_clock_mv": -100,
            "max_clock_mv": 1100,
            "max_sample_ps": 500,
            "u_ps": 40,
            "u_mv": 5,
            "u_c": 1,
            "tolerance_ps": 650,
            "reference_ps": 80000,
            "reference_u_ps": 50,
            "energy": (
                {
                    "rail": "fixture_all",
                    "start_ps": -3500,
                    "stop_ps": 198000,
                    "u_pj": 0.005,
                }
                if energy
                else None
            ),
        },
    }


def shifted(pre, post, index, period, kind, policy="original"):
    """Inject a known error in a selected bit. Inhibited and guard runs remain correct."""
    case = p.TRIALS[index]
    if kind != "sample" or case.inhibit:
        return pre, post
    data = bytearray(post)
    faults = (
        (0, 0)
        if case.bypass
        else ((44000, 56000) if case.ones == 31 else (56000, 44000))
    )
    if policy in p.PRELOADS:
        # Hold bits 30 and 31 below a known threshold. A retained
        # bit can be numerically correct on exactly one of the arms.
        for lane, boundary in enumerate(faults):
            if period < boundary:
                k = 4 * lane + 3
                data[k] = (data[k] & 0x3F) | (pre[k] & 0xC0)
        return pre, bytes(data)
    if policy == "applied":
        faults = faults[::-1]
    elif policy == "coupled" and not case.bypass:
        faults = (50000, 50000)
    for lane, boundary in enumerate(faults):
        if period < boundary:
            # Corrupt the two most significant bits and deliberately one off-target bit.
            data[4 * lane + 3] ^= 0xC0
            data[4 * lane] ^= 1
    # A deliberately nonuniform reference. No count-to-time calibration is implied.
    if period <= 47000:
        data[22:24] = b"\x2d\x81"
    return pre, bytes(data)


def legacy_response(event):
    kind, _, _, _, period = event
    index, policy = p.trial(event)
    if policy == "original":
        pre, post = read.truth(index, "omitted"), read.truth(index, "complete")
    else:
        from .targets.observe import truth

        steps = p.action(event)["steps"].splitlines()
        a, q = (
            int.from_bytes(
                bytes(int(cmd[3:], 16) for cmd in steps[j : j + 4]), "little"
            )
            for j in (3, 7)
        )
        pre, post, _ = truth(index, a, q)
    pre, post = shifted(pre, post, index, period, kind, policy)
    current = (
        {
            "original": 110,
            "coupled": 112,
            "applied": 105,
            "first": 108,
            "second": 109,
        }[policy]
        if not p.TRIALS[index].inhibit
        else 100
    )
    return pre, post, current


def make_trace(cfg, event, plan=None):
    kind, _, _, _, period = event
    reference = kind in ("before", "after")
    energy = not reference and cfg["calibration"]["energy"] is not None
    header = ",".join(scope.header(reference, energy)) + "\n"
    lines = [header]
    start = 0
    unit = 500
    if not reference:
        if plan is not None and plan["schema"] == p.SELECTOR:
            from .selector import artificial

            pre, post, current = artificial(plan, event)
        else:
            pre, post, current = legacy_response(event)
        rail = f",1000,{current}" if energy else ""

        def add_scan(bank):
            nonlocal start
            for addr in p.tile_capture.ORDER:
                value = bank[addr]
                for j in range(7):
                    lines.append(
                        f"{start},0,1,1,{addr:02X},00,{int(j == 3)},{value:02X}{rail}\n"
                    )
                    start += unit

        add_scan(pre)
    first = start + 8000
    end = first + (205000 if energy else 2 * period + 8000)
    for k in range(start, end, unit):
        t = k - first
        high = 0 <= t < period // 2 or period <= t < period + period // 2
        columns = "" if reference else ",1,1,C1,AD,0,00" + rail
        lines.append(f"{k},{1000 if high else 0}{columns}\n")
    if not reference:
        start = end
        add_scan(post)
    return "".join(lines).encode("ascii")


class Fixture:
    source = p.SIM

    def __init__(self, plan):
        require(plan["config"]["source"] == self.source, "fixture only")
        self.plan = plan
        self.idle = True

    def isolated(self):
        return self.idle

    def isolate(self):
        self.idle = True

    def record(self, i, action):
        self.idle = False
        event = self.plan["events"][i]
        require(action == p.action(event, self.plan), "command mismatch")
        return make_trace(self.plan["config"], event, self.plan), {
            "time": "2026-01-02T12:00:00Z",
            "voltage_mv": 1000,
            "temperature_c": 25,
        }


def run(folder, cfg):
    folder.mkdir(parents=True, exist_ok=False)
    p.write(folder / "config.json", p.canonical(cfg))
    plan = p.plan(cfg)
    prep = folder / "plan.json"
    body = p.canonical(plan)
    p.write(prep, body)
    stamp = digest(body)
    raw = folder / "raw"
    receipt = collect.collect(prep, stamp, raw, Fixture(plan))
    p.write(
        folder / "digests.json", p.canonical({"pretest": stamp, "completion": receipt})
    )
    return stamp, receipt


if __name__ == "__main__":
    from .analysis import summarize

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument(
        "--layout", choices=(*p.MODES, *p.SELECTOR_MODES), default="carrytile"
    )
    parser.add_argument("--no-energy", action="store_true")
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--paired", action="store_true", help="exercise three preloads per control"
    )
    group.add_argument(
        "--complement",
        action="store_true",
        help="compare the two frozen complementary inputs",
    )
    args = parser.parse_args()
    directory = args.folder
    config = settings(args.layout, not args.no_energy)
    if args.paired:
        from .paired import SETTING

        config["preload_comparison"] = SETTING
    if args.complement:
        config["preload_comparison"] = p.COMPLEMENT
    stamp, receipt = run(directory, config)
    plan, rows = collect.replay(
        directory / "plan.json", stamp, directory / "raw", receipt
    )
    result = summarize(plan, rows)
    result.update(plan_sha256=stamp, record_sha256=receipt)
    p.write(directory / "report.json", p.canonical(result))
    print("Synthetic fixture only. No hardware accessed.")
    print(
        json.dumps(
            {
                "pretest": stamp,
                "completion": receipt,
                "events": len(rows),
                "counts": result["counts"],
            },
            indent=2,
        )
    )
