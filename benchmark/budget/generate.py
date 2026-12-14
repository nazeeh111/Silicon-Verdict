"""Repeat 32 previous decisions, then generate the new proposals with runtime digests."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "benchmark/unmapped"))
import digits
import issue
import rewrite as r
from rewrite import encoded, hashfile, require, sha

PLAN = "14a8dfe5770ec1519699fc531885ad747cde6bf1a4ce1525b28ca963fad24de8"
OLD = "3c2f07a13330402bd04dd8faf793743200d6bbdb77d6a45ba4efb02767353e5e"
RUNTIME = "2a46b645953192ec1cb2bfe09379e0f47cffebb25b1972581166c351e31d97f2"
TARGET = HERE / "records"
SLABS = ("amber", "blue")


def store(file, raw):
    file.parent.mkdir(exist_ok=True, parents=True)
    if not file.exists():
        with file.open("xb") as stream:
            stream.write(raw)
    require(file.read_bytes() == raw, "unexpected existing record " + file.name)


def populations():
    require(
        hashfile(HERE / "plan.md") == PLAN
        and hashfile(digits.SCHEDULE) == issue.PLANNED
        and hashfile(digits.TRACE) == OLD,
        "wrong plan or original tasks",
    )
    frame = json.loads(digits.SCHEDULE.read_bytes())
    previous = r.tasks(frame)
    pool = [k for k in r.order() if k not in previous]
    require(
        len(pool) == len(set(pool)) == 88
        and len(previous) == 32
        and set(pool) | previous.keys() == r.FRAME.keys(),
        "incomplete complement",
    )
    return frame, {
        side: {
            **frame,
            "sample": pool[i * 44 : (i + 1) * 44],
            "stress": [],
            "schema": "sv-mapping-budget-1",
            "batch": side,
            "budget_plan": PLAN,
            "original_frame": issue.PLANNED,
        }
        for i, side in enumerate(SLABS)
    }


def runtime():
    file = r.RESULT / "runtime.json"
    require(hashfile(file) == RUNTIME, "different runtime declaration")
    return json.loads(file.read_bytes())["products_sha256"]


def environment(score, model):
    hashes = {
        name: hashfile(score if name == "score" else score.parent / "bin" / name)
        for name in runtime()
    }
    require(
        hashes == runtime()
        and hashfile(model) == digits.WEIGHT
        and hashfile(digits.DRIVER) == digits.SOURCE,
        "runtime change",
    )
    print("Bound executable", hashes["score"], flush=True)
    return hashes


def run(score, model, root):
    """Checkpoint every 44 prompts so a slow invocation need not restart a bit."""

    def fetch(i, batch):
        folder = root / str(i)
        folder.mkdir(exist_ok=True, parents=True)
        keys = list(batch)
        replies = {}
        for offset in range(0, len(keys), 44):
            group = keys[offset : offset + 44]
            for key in group:
                store(folder / (key + ".txt"), batch[key].encode())
            tag = str(offset // 44)
            output = folder / (tag + ".json")
            paths = [folder / (k + ".txt") for k in group]
            query = sha(encoded({k: batch[k] for k in group}))
            if not output.exists():
                print("Generate", root.name, i, offset, len(group), flush=True)
                with (folder / (tag + ".log")).open("ab") as log:
                    data = subprocess.run(
                        [score, model, "-", *paths],
                        check=True,
                        stdout=subprocess.PIPE,
                        stderr=log,
                        timeout=5400,
                    ).stdout
                require(len(data.splitlines()) == len(group), "missing native result")
                store(
                    output,
                    encoded(
                        {
                            "request": query,
                            "answer": data.decode(),
                            "binary": hashfile(score),
                            "weights": digits.WEIGHT,
                            "response_sha256": sha(data),
                        }
                    ),
                )
            receipt = json.loads(output.read_bytes())
            body = receipt["answer"]
            require(
                receipt["request"] == query
                and receipt["binary"] == runtime()["score"]
                and receipt["weights"] == digits.WEIGHT
                and receipt["response_sha256"] == sha(body.encode()),
                "checkpoint mismatch",
            )
            replies.update(dict(zip(group, body.splitlines(), strict=True)))
        return replies

    return fetch


def continuity(replies=None):
    ref = json.loads(digits.TRACE.read_bytes())
    jobs = [c for c in ref["calls"] if c["bit"] == 0]
    require(len(jobs) == 32 and len({v["task"] for v in jobs}) == 32, "prior decisions")
    prompts = {t["id"]: t["prompt"] for c in jobs for t in c["trace"]}
    if replies is None:
        return prompts
    require(
        len(prompts) == len(replies) == 128 and prompts.keys() == replies.keys(),
        "incomplete control",
    )
    rows = []
    for c in jobs:
        actual = [replies[t["id"]] for t in c["trace"]]
        first = [t["response"] for t in c["trace"]]
        pos = digits.decode(actual)[0]
        rows.append(
            {
                "task": c["task"],
                "previous": c["choice"],
                "generated": pos,
                "exact": sum(a == b for a, b in zip(actual, first, strict=True)),
            }
        )
    return {
        "comparison": rows,
        "matches": sum(v["previous"] == v["generated"] for v in rows),
        "exact": sum(v["exact"] for v in rows),
        "previous": OLD,
        "replies": replies,
        "prompt_sha256": sha(encoded(prompts)),
        "runtime": RUNTIME,
        "products": runtime(),
        "physical": False,
        "approved": False,
    }


def inspect(folder):
    _, cohorts = populations()
    earlier = json.loads((folder / "control.json").read_bytes())
    require(continuity(earlier["replies"]) == earlier, "control summary")
    print(
        earlier["matches"], "matched decisions", earlier["exact"], "matched responses"
    )
    out = {}
    for name, frame in cohorts.items():
        file = folder / name / "digits.json"
        trace = json.loads(file.read_bytes())
        choices = digits.verify(frame, trace)
        require(set(choices) == set(frame["sample"]), "missing source")
        out[name] = {
            "trace": hashfile(file),
            "count": len(trace["calls"]),
            "cohort": frame["sample"],
            "frame": sha(encoded(frame)),
        }
    return {
        "batches": out,
        "plan": PLAN,
        "protocol": hashfile(HERE / "generate.py"),
        "control": hashfile(folder / "control.json"),
        "runtime": RUNTIME,
        "executable": runtime(),
        "weights": digits.WEIGHT,
        "driver": digits.SOURCE,
        "physical": False,
        "approved": False,
    }


def emit(root, score, model):
    original = environment(score, model)
    _, cohorts = populations()
    replies = run(score, model, root / "continuity")("repeat", continuity())
    control = continuity(replies)
    store(root / "control.json", encoded(control))
    print("Repeated", control["matches"], control["exact"], flush=True)
    for k, frame in cohorts.items():
        output = root / k
        data = digits.generate(frame, run(score, model, output))
        digits.verify(frame, data)
        store(output / "digits.json", encoded(data))
        print(k, len(data["calls"]), flush=True)
    require(original == environment(score, model), "changed products")
    store(root / "generated.json", encoded(inspect(root)))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path)
    p.add_argument("--score", type=Path)
    p.add_argument("--model", type=Path)
    p.add_argument("--retain", type=Path)
    a = p.parse_args()
    if a.out:
        require(a.model and a.score and not a.retain, "runtime required")
        emit(a.out, a.score, a.model)
    if a.retain:
        require(
            encoded(inspect(a.retain)) == (a.retain / "generated.json").read_bytes(),
            "unverified proposals",
        )
        for f in (
            "control.json",
            "generated.json",
            *(k + "/digits.json" for k in SLABS),
        ):
            store(TARGET / f, (a.retain / f).read_bytes())
    base = a.out or TARGET
    require(
        encoded(inspect(base)) == (base / "generated.json").read_bytes(),
        "stale manifest",
    )
    print("GENERATED", hashfile(base / "generated.json"))
