"""Generate a signed expansion with local Qwen logits, one digit pair at a time."""

import argparse
import json
import math
import subprocess
from pathlib import Path

import rewrite as r
from rewrite import require

DRIVER = r.HOME.parent / "recoding/score.cpp"
WEIGHT = "7f4030143c1c477224c5434f8272c662a8b042079a0a584f0a27a1684fe2e1fa"
SOURCE = "a043424b0d7a17f78112cb9e987d10843981fb9c34f71b3721c2659306d19f11"
TRACE = r.RESULT / "digits.json"
SCHEDULE = r.RESULT / "frame.json"
PAIRS = ((1, 1), (1, -1), (-1, 1), (-1, -1))


def options(x, y):
    return tuple((i * (x & 1), j * (y & 1)) for i, j in PAIRS)


def prompt(start, i, current, history, rotation):
    u, v = current
    signs = options(u, v)
    options_ordered = signs[rotation:] + signs[:rotation]
    lines = [
        f"Generate ({start[0]}*a+{start[1]}*b) mod 256 to minimize IHP CMOS5L mapped delay.",
        "Select the next signed digit pair. Terms use balanced sums then one subtraction.",
        f"At bit {i} the remaining coefficients are {u},{v}. Lower digits: {history}.",
    ]
    for letter, (x, y) in zip("ABCD", options_ordered, strict=True):
        lines.append(f"{letter}: ({x},{y}) then ({(u - x) // 2},{(v - y) // 2})")
    return "\n".join([*lines, "One letter only. /no_think"])


def score(raw):
    vals = raw.split()
    require(
        len(vals) == 9
        and 0 < int(vals[0]) <= 1024
        and list(map(int, vals[1::2])) == [32, 33, 34, 35],
        "unexpected tokenizer",
    )
    vec = list(map(float, vals[2::2]))
    require(all(math.isfinite(v) for v in vec), "nonfinite scores")
    return vec


def decode(records):
    require(len(records) == 4, "incomplete rotations")
    ranked = [score(s) for s in records]
    totals = [
        math.fsum(v[(j - rot) % 4] for rot, v in enumerate(ranked)) for j in range(4)
    ]
    per_rotation = [
        (values.index(max(values)) + rot) % 4 for rot, values in enumerate(ranked)
    ]
    return totals.index(max(totals)), per_rotation


def compile_steps(steps):
    return r.group(
        (src, digit, j)
        for src in (0, 1)
        for j, pair in enumerate(steps)
        if (digit := pair[src])
    )


def generate(data, runner):
    cohort = r.tasks(data)
    remainder = dict(cohort)
    history = {k: [] for k in cohort}
    calls = []
    for i in range(8):
        batch = {}
        for task, coeffs in cohort.items():
            x, y = remainder[task]
            if i == 7 or x % 2 == y % 2 == 0:
                continue
            for rot in range(4):
                key = f"{task}-{i}-{rot}"
                batch[key] = prompt(coeffs, i, (x, y), history[task], rot)
        replies = runner(i, batch) if batch else {}
        require(replies.keys() == batch.keys(), "incomplete or extra digit requests")
        for task, coeffs in cohort.items():
            x, y = remainder[task]
            if task + f"-{i}-0" in batch:
                keys = [f"{task}-{i}-{rot}" for rot in range(4)]
                raw = [replies[k] for k in keys]
                winner, each = decode(raw)
                legal = options(x, y)
                a, b = legal[winner]
                calls.append(
                    {
                        "task": task,
                        "bit": i,
                        "before": [x, y],
                        "choice": winner,
                        "selected": [a, b],
                        "unanimous": all(legal[t] == (a, b) for t in each),
                        "trace": [
                            {"id": key, "prompt": batch[key], "response": replies[key]}
                            for key in keys
                        ],
                    }
                )
            else:
                a, b = x % 2, y % 2
            require((x - a) % 2 == (y - b) % 2 == 0, "digit parity")
            history[task].append([a, b])
            remainder[task] = ((x - a) // 2, (y - b) // 2)
            for col, c in enumerate(coeffs):
                carry = remainder[task][col] << (i + 1)
                lower = sum(pair[col] << j for j, pair in enumerate(history[task]))
                require(carry + lower == c, "signed digit conservation")
    for task, pairs in history.items():
        require(
            remainder[task] == (0, 0) and r.exact(compile_steps(pairs)) == cohort[task],
            "incomplete digit expression",
        )
    return {
        "schema": "sv-digit-1",
        "physical": False,
        "approved": False,
        "protocol": r.PRIOR,
        "driver": SOURCE,
        "gguf": WEIGHT,
        "frame": r.sha(r.encoded(data)),
        "steps": history,
        "calls": calls,
    }


def execute(binary, model, folder):
    require(
        r.hashfile(model) == WEIGHT and r.hashfile(DRIVER) == SOURCE,
        "model or driver mismatch",
    )
    folder.mkdir(exist_ok=True, parents=True)

    def run(i, batch):
        directory = folder / str(i)
        directory.mkdir(exist_ok=True)
        paths = []
        for key, value in batch.items():
            target = directory / (key + ".txt")
            if not target.exists():
                target.write_bytes(value.encode())
            require(target.read_bytes() == value.encode(), "prompt drift")
            paths.append(target)
        done = directory / "responses.txt"
        if not done.exists():
            print("Generating", len(paths), "responses at bit", i, flush=True)
            with (directory / "engine.log").open("ab") as log:
                result = subprocess.run(
                    [binary, model, "-", *paths],
                    check=True,
                    timeout=5400,
                    stdout=subprocess.PIPE,
                    stderr=log,
                )
            require(
                len(result.stdout.splitlines()) == len(paths), "incomplete inference"
            )
            with done.open("xb") as out:
                out.write(result.stdout)
        return dict(zip(batch, done.read_text().splitlines(), strict=True))

    return run


def verify(data, trace):
    saved = {t["id"]: t["response"] for c in trace["calls"] for t in c["trace"]}
    require(
        r.hashfile(DRIVER) == SOURCE
        and generate(data, lambda i, batch: {name: saved[name] for name in batch})
        == trace,
        "changed token log or digit choice",
    )
    return trace["steps"]


def generate_files(binary, model, directory):
    data = json.loads(SCHEDULE.read_bytes())
    result = generate(data, execute(binary, model, directory))
    destination = directory / "digits.json"
    with destination.open("xb") as out:
        out.write(r.encoded(result))
    verify(data, json.loads(destination.read_bytes()))
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path)
    parser.add_argument("--score", type=Path)
    parser.add_argument("--out", type=Path)
    a = parser.parse_args()
    if a.out:
        require(a.score and a.model, "model file and native driver are both required")
        target = generate_files(a.score, a.model, a.out)
    else:
        target = TRACE
    trace = json.loads(target.read_bytes())
    verify(json.loads(SCHEDULE.read_bytes()), trace)
    print(
        target,
        r.hashfile(target),
        len(trace["calls"]),
        "decisions",
        sum(k["unanimous"] for k in trace["calls"]),
        "unanimous",
    )
