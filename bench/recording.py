"""Write-ahead, per-scan acquisition and independent replay for a stopped-clock test."""

from types import ModuleType
from typing import NamedTuple

from .feedback import protocol
from .model import digest, dumps, loads, names, number, require, sha, utc


def environment(values, f, prior):
    require(type(values) is list and len(values) == 3, "environment record")
    mv, t, stamp = values
    c = f["calibration"]
    now = utc(stamp)
    require(
        utc(c["valid_from"]) <= now < utc(c["valid_until"])
        and (prior is None or now >= prior),
        "invalid time or expired calibration",
    )
    require(
        number(mv)
        and number(t)
        and abs(mv - f["voltage_mv"]) + c["u_mv"] <= f["tolerance_mv"]
        and abs(t - f["temperature_c"]) + c["u_c"] <= f["tolerance_c"],
        "environment drift",
    )
    return now


def tracefile(root, index):
    return root / f"{index:06d}.csv"


def line(x):
    return (dumps(x) + "\n").encode("ascii")


class Recorder(NamedTuple):
    """Bind one complete family of command, readout and scoring functions."""

    plan: ModuleType
    model: ModuleType
    analysis: ModuleType

    def collect(self, rig, lock, procedure, pin, root):
        """Use only a caller-supplied, separately qualified adapter.

        Every scan, even one that fails a control, is logged before it is checked.
        A partial directory without a complete footer cannot produce a score.
        """
        plan, model, _ = self
        f = plan.resolve(lock, procedure, pin)
        require(rig.source == f["source"], "rig and plan source disagree")
        root.mkdir(parents=True, exist_ok=False)
        header = plan.metadata(f, pin)
        prior = None
        with (root / "events.jsonl").open("xb") as stream:
            tail = digest(line(header))
            stream.write(line(header))
            stream.flush()

            def push(**data):
                nonlocal tail
                raw = line(dict(data, previous=tail))
                stream.write(raw)
                stream.flush()
                tail = digest(raw)

            def observe(path, reads):
                def append(name, reply):
                    if name == "trace":
                        require(type(reply) is bytes, "trace must be bytes")
                        with path.open("xb") as out:
                            out.write(reply)
                        push(trace=digest(reply))
                        reply = None
                    else:
                        push(scan=name, values=reply)
                    reads.append([name, reply])

                return append

            count = 0
            for index, event in enumerate(plan.sequence(f)):
                require(rig.isolated() is True, "not isolated before event")
                before = list(rig.environment())
                push(index=index, event=event, before=before)
                prior = environment(before, f, prior)
                path = tracefile(root, index)
                scans = []
                sink = observe(path, scans)
                if event[0] in ("before", "after"):
                    sink("trace", rig.calibrate(event[-1]))
                    scans = []
                else:
                    inputs = plan.inputs(f, event)
                    result = model.transact(
                        rig.adapter(list(event)), f["layout"], inputs, event[-1], sink
                    )
                isolated = rig.isolated()
                after = list(rig.environment())
                push(after=after, isolated=isolated)
                require(isolated is True, "isolation unconfirmed")
                prior = environment(after, f, prior)
                errors, _ = model.measure(f, event, scans)
                protocol.clock(path, f, event)
                if event[0] not in ("before", "after"):
                    require(
                        result["same"]
                        and result["controls"]
                        and result["mismatch"] == errors,
                        "firmware and replay disagree",
                    )
                count += 1
            # Check the whole recording before writing the successful footer.
            # No adapter-specific log, stale waveform or changed plan may be
            # accompanied by our completion record.
            footer = line({"complete": count, "previous": tail})
            result = self._read(lock, procedure, pin, root, digest(footer), footer)
            stream.write(footer)
            stream.flush()
        return result

    def replay(self, lock, procedure, pin, root, end=None):
        """Recompute events, verify the chain, raw traces and optional public final hash."""
        return self._read(lock, procedure, pin, root, end, None)

    def _read(self, lock, procedure, pin, root, end, pending):
        plan, model, analysis = self
        f = plan.resolve(lock, procedure, pin)
        header = plan.metadata(f, pin)
        require(root.is_dir() and not root.is_symlink(), "archive directory")
        files = list(root.iterdir())
        require(
            all(x.is_file() and not x.is_symlink() for x in files),
            "non-regular archive member",
        )
        require(
            {x.name for x in files}
            == {"events.jsonl"}
            | {tracefile(root, i).name for i, _ in enumerate(plan.sequence(f))},
            "archive inventory",
        )
        events = []
        prior = None
        with (root / "events.jsonl").open("rb") as stream:
            require(stream.readline() == line(header), "wrong recording identity")
            tail = digest(line(header))

            def pull(keys, proposed=None):
                nonlocal tail
                raw = stream.readline() if proposed is None else proposed
                require(raw, "unfinished recording")
                obj = loads(raw)
                names(obj, keys + " previous")
                require(
                    obj.pop("previous") == tail
                    and line(dict(obj, previous=tail)) == raw,
                    "broken event chain",
                )
                tail = digest(raw)
                return obj

            for index, event in enumerate(plan.sequence(f)):
                start = pull("index event before")
                require(
                    type(start["index"]) is int
                    and start["index"] == index
                    and dumps(start["event"]) == dumps(event),
                    "changed schedule",
                )
                prior = environment(start["before"], f, prior)
                path = tracefile(root, index)
                scans = []
                ref = event[0] in ("before", "after")
                for key, _ in [("trace", None)] if ref else model.template(f["layout"]):
                    if key == "trace":
                        require(pull("trace")["trace"] == sha(path), "changed waveform")
                        if not ref:
                            scans.append(["trace", None])
                    else:
                        reply = pull("scan values")
                        require(reply["scan"] == key, "out-of-order scan")
                        scans.append([key, reply["values"]])
                stop = pull("after isolated")
                require(stop["isolated"] is True, "not isolated")
                prior = environment(stop["after"], f, prior)
                timing = protocol.clock(path, f, event)
                wrong, misses = model.measure(f, event, scans)
                rail = None
                if timing.rail_pj is not None:
                    error = f["calibration"]["energy"]["u_pj"]
                    rail = [timing.rail_pj - error, timing.rail_pj + error]
                events.append(
                    {
                        "event": event,
                        "before": start["before"],
                        "after": stop["after"],
                        "failed_bytes": wrong,
                        "target_misses": misses,
                        "interval_ps": [timing.lower_ps, timing.upper_ps],
                        "rail_pj": rail,
                        "rail_minus_zero_pj": None,
                    }
                )
            require(
                dumps(pull("complete", pending)) == dumps({"complete": len(events)})
                and not stream.read(1),
                "invalid run footer",
            )
        require(end is None or tail == end, "wrong published archive digest")
        scores = analysis.summarize(f, events)
        return dict(header, events=events, summary=scores, final_digest=tail)


def worst_copy(thresholds, lanes, winner):
    values = [thresholds[str(j)] for j in lanes]
    if any(v[0] != "bracketed" for v in values):
        return {"order": "unresolved", "thresholds_ps": None, "regret_ps": None}
    bounds = [[max(a[1], b[1]), max(a[2], b[2])] for a, b in (values[:2], values[2:])]
    picked, alternative = bounds[winner], bounds[1 - winner]
    lower = picked[0] - alternative[1]
    upper = picked[1] - alternative[0]
    return {
        "order": "agrees" if upper < 0 else "reverses" if lower > 0 else "overlap",
        "thresholds_ps": bounds,
        "regret_ps": [max(0, lower), max(0, upper)],
    }
