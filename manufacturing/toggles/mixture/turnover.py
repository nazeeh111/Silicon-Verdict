"""Turn the remaining one-launch comparisons into integer workload endpoints."""

import argparse
import gzip
import json
from pathlib import Path

from . import component as c
from . import network as n
from .screen import HERE, PINS, PPM, digest, require, signal

PINS_MOMENTS = {
    "mixed": "cf18fcbf67e79be6c7c1d53c63dea3c8e8a39fdbd053426c6397bab71e821371",
    "swapped": "7e61e5daf8bdc33daa71d7149bdf9021e20aff7955eae2ebbade04dc9743cfa7",
}
# Convert printed edge weights times 50,000 to squared-voltage units.
UNIT = c.VV // 50_000


def data(mode, folder):
    raw = (folder / (mode + "-moments.json")).read_bytes()
    require(digest(raw) == PINS_MOMENTS[mode], "different terminal moments")
    metadata = json.loads(raw)
    require(
        metadata["plan"] == n.PLAN
        and metadata["revision"] == n.LABEL
        and metadata["parent"] == n.SUMMARIES[mode]
        and metadata["assignment"] == mode
        and metadata["physical"] is metadata["approved"] is False,
        "different cohort",
    )
    return metadata


class Assignment:
    def __init__(self, mode, folder):
        record = data(mode, folder)
        self.mode = mode
        self.cases = n.rows(mode)
        self.items = [c.Component(i) for i in record["components"]]
        self.index = {k for block in self.items for k in block.keys}
        self.uniform, self.rows = signal(mode)
        previous = json.loads(
            gzip.decompress((HERE / (mode + "-edges.json.gz")).read_bytes())
        )
        self.labels = list(map(tuple, previous["edges"]))
        self.terms = previous["terms"]
        require(
            {k for k in self.labels if k[1] >= record["ports"]} == self.index
            and len(self.index) == sum(len(t.keys) for t in self.items),
            "floating membership",
        )

    def nominal_check(self):
        ordered = {k: i for i, k in enumerate(self.labels)}
        count = 0
        for word in sorted({m["repeated_word"] for m in self.cases}):
            base = self.terms["sum"]
            extra = self.terms[str(word)]
            for k in (0, 1):
                for item in self.items:
                    for edge, values in zip(
                        item.keys, item.nominal(word, k), strict=True
                    ):
                        i = ordered[edge]
                        line = [
                            a + k * b for a, b in zip(base[i], extra[i], strict=True)
                        ]
                        require(
                            all(
                                line[j] <= values[j] <= values[j + 1] <= line[j + 1]
                                for j in (0, 2)
                            ),
                            "nominal edge",
                        )
                        count += 1
        return count

    def constant(self, rad, diff, word, k):
        nominal = self.uniform.add(self.rows[word], k)
        sums = [0, 0, 0, 0]
        fixed = {}
        lower = upper = 0
        for key, first, second in zip(
            self.labels, self.terms["sum"], self.terms[str(word)], strict=True
        ):
            values = [x + k * y for x, y in zip(first, second, strict=True)]
            for j, v in enumerate(values):
                sums[j] += v
            if key in self.index:
                continue
            low = (c.K - diff) * values[2] - (c.K + diff) * values[1]
            high = (c.K - diff) * values[3] - (c.K + diff) * values[0]
            u = -1 if high >= 0 else 1
            lower += min((rad - 1) * low, (rad + 1) * low)
            upper += (rad + u) * high
            fixed[key] = u
        # The sum of every identical term omitted from both sides. Taking
        # +r on all of these edges is jointly optimal and attainable.
        common_min = max(0, nominal.w0 - sums[1], nominal.e0 - sums[3])
        common_max = min(nominal.w1 - sums[0], nominal.e1 - sums[2])
        require(common_min <= common_max, "different identical energy")
        lower -= 2 * diff * (rad + 1) * common_max
        upper -= 2 * diff * (rad + 1) * common_min
        return lower * UNIT, upper * UNIT, fixed

    def budget(self, rad, diff, word, k):
        lower, upper, corner = self.constant(rad, diff, word, k)
        frozen = 0
        steps = 0
        widest = 0
        trace = []
        for item in self.items:
            l, h, v, m, t = item.minimize(rad, diff, word, k)
            trace.append(t)
            lower += l
            upper += h
            frozen += m
            steps += len(t)
            widest = max(widest, h - l)
            corner.update(zip(item.keys, v, strict=True))
        require(
            len(corner) == len(self.labels) and lower <= upper, "endpoint evaluation"
        )
        cmd = bytes(corner[key] + 1 for key in self.labels)
        unit = rad * c.K * c.VV * 10**9
        print(
            self.mode,
            rad,
            diff,
            word,
            k,
            round(lower / unit, 10),
            round(upper / unit, 10),
            "fixed",
            frozen,
            "widest",
            round(widest / unit, 10),
            "steps",
            steps,
            flush=True,
        )
        return {
            "repeats": k,
            "lower": lower,
            "upper": upper,
            "scale": unit,
            "minimized": frozen,
            "states": steps,
            "adverse": digest(cmd),
            "steps": trace,
        }


def close(model, row):
    left = row["strict_through"]
    right = row["reversed_at"]
    word = row["repeated_word"]
    q = PPM // row["common_ppm"]
    diff = row["differential_ppm"] // 25
    cache = {}

    def trial(k):
        if k not in cache:
            cache[k] = model.budget(q, diff, word, k)
        return cache[k]

    lower = left
    upper = right
    open_case = None
    # Bounds in the previous experiment were symmetric in the unresolved
    # floating response. Start in the center and test its adjacent integer.
    candidate = (left + right) // 2
    while lower + 1 < upper:
        checked = trial(candidate)
        if checked["lower"] > 0:
            lower = candidate
            candidate = lower + 1 if lower + 1 not in cache else (lower + upper) // 2
        elif checked["upper"] < 0:
            upper = candidate
            candidate = upper - 1 if upper - 1 not in cache else (lower + upper) // 2
        else:
            open_case = candidate
            break
        if len(cache) > 3:
            candidate = (lower + upper) // 2
    require(open_case is None, "unresolved near tie at " + str(open_case))
    require(left <= lower < upper <= right and upper == lower + 1, "out of bracket")
    a, b = trial(lower), trial(upper)
    require(a["lower"] > 0 > b["upper"], "not a turnover")
    return {
        "common_ppm": row["common_ppm"],
        "differential_ppm": row["differential_ppm"],
        "retained_word": word,
        "strict_through": a,
        "first_reverse": b,
    }


def process(mode, folder):
    model = Assignment(mode, folder)
    count = model.nominal_check()
    results = [close(model, case) for case in model.cases]
    proof = []
    for record in results:
        for which in ("strict_through", "first_reverse"):
            proof.append(record[which].pop("steps"))
    body = json.dumps(proof, separators=(",", ":")).encode("ascii")
    answer = {
        "mode": mode,
        "revision": n.LABEL,
        "plan": n.PLAN,
        "original": n.SUMMARIES[mode],
        "moments": PINS_MOMENTS[mode],
        "certificate": digest(body),
        "comparison_rows": count,
        "decision": "HOLD",
        "physical": False,
        "approved": False,
        "correction": results,
    }
    return n.canonical(answer), body


def publish(mode, folder, out):
    summary, trace = process(mode, folder)
    first = out / (mode + "-turnover.json")
    second = out / (mode + "-faces.json.gz")
    if out.resolve() != HERE:
        out.mkdir(exist_ok=True, parents=True)
        if not first.exists():
            with first.open("xb") as f:
                f.write(summary)
        if not second.exists():
            with second.open("xb") as f:
                f.write(gzip.compress(trace, compresslevel=4, mtime=0))
    require(
        first.read_bytes() == summary and gzip.decompress(second.read_bytes()) == trace,
        "agreement",
    )
    print(mode, digest(summary), digest(trace), "verified HOLD", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=PINS)
    cli.add_argument("--out", type=Path, default=HERE)
    cli.add_argument("--inputs", type=Path, default=HERE)
    opt = cli.parse_args()
    publish(opt.mode, opt.inputs, opt.out)
