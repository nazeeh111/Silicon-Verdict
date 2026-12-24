"""Run exactly one inference trial against the pinned public Trace-RTL-1B release."""

import json
import platform
import subprocess
import sys

from .program import (
    BUILD,
    LOCK,
    MODES,
    RELEASE,
    SETTINGS,
    SIZES,
    audit,
    canonical,
    need,
    sha,
)


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()


def identify(upstream):
    need(git(upstream, "rev-parse", "HEAD") == RELEASE["source"], "upstream revision")
    need(
        not git(upstream, "status", "--porcelain", "--untracked-files=no"),
        "modified upstream",
    )
    weights = upstream / "forge" / "weights"
    for name, expected in RELEASE["weights"].items():
        need(sha(weights / name) == expected, "wrong base or index")
    for part in RELEASE["shards"]:
        file = weights / "switch-1b" / part["name"]
        need(
            not file.is_symlink()
            and file.stat().st_size == part["bytes"]
            and sha(file) == part["sha256"],
            "wrong shard",
        )
    return weights


def task(spec, p, mask):
    full, wires = spec.axes(3 + p)
    factors = [wires[2 * j] & wires[2 * j + 1] for j in range(p)]
    terms = factors + list(wires[2 * p :])
    a, b, c = [x ^ (full if mask & (1 << j) else 0) for j, x in enumerate(terms)]
    parity = a ^ b ^ c
    carry = (a & b) | (a & c) | (b & c)
    return spec.Problem(wires, spec.parts(parity, carry, full), full)


def encode(solution):
    return {
        "gates": [list(g) for g in solution.gates],
        "roots": list(solution.roots),
        "charge": solution.charge(),
    }


def main():
    upstream = BUILD / "upstream"
    weights = identify(upstream)
    import numpy as np
    import safetensors
    import torch

    sys.path[:0] = [
        str(upstream / "forge" / part)
        for part in ("relation", "agent", "recover", "credit", "engine")
    ]
    import shrink
    import specification as spec
    import switch_model

    for module in (spec, shrink, switch_model):
        need(
            module.__file__
            == str(upstream / "forge" / "relation" / (module.__name__ + ".py")),
            "module path",
        )
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.manual_seed(829)
    torch.use_deterministic_algorithms(True)
    with open("/proc/cpuinfo") as info:
        cpu = next(
            (
                line.split(":", 1)[1].strip()
                for line in info
                if line.startswith("model name")
            ),
            platform.machine(),
        )
    env = {
        "python": platform.python_version(),
        "cpu": cpu,
        "numpy": np.__version__,
        "pytorch": torch.__version__,
        "safetensors": safetensors.__version__,
        "compiler": subprocess.check_output(
            ["c++", "--version"], text=True
        ).splitlines()[0],
        "source": git(upstream, "rev-parse", "HEAD"),
        "threads": torch.get_num_threads(),
    }
    print(env)
    groups = []
    # Run each variant from its own pristine loader. The cache contains weights only.
    with torch.inference_mode():
        models = {}
        for name, mode in MODES.items():
            if mode is None:
                models[name] = "contract"
            else:
                model = switch_model.Policy(
                    weights / "switch-1b.safetensors",
                    weights / "wide-scratch-327.safetensors",
                    int8=False,
                    ablation=mode,
                    capacity=12,
                )
                need(model.meta["parameters"] == SIZES, "unexpected parameter count")
                models[name] = model
        if sys.argv[1:] == ["--orbits"]:
            from .orbits.run import generate

            return generate(spec, shrink, models, env)
        if sys.argv[1:] == ["--diagnose"]:
            from .diagnose import generate

            return generate(spec, shrink, models, env)
        need(len(sys.argv) == 1, "unknown experiment")
        for p in range(4):
            tasks = [task(spec, p, mask) for mask in range(8)]
            for name, model in models.items():
                if name != "contract":
                    model.visits.clear()
                programs, counts = shrink.reduce_batch(
                    tasks, [7 + p] * 8, model, limit=7 + p, **SETTINGS
                )
                visits = (
                    {}
                    if name == "contract"
                    else {str(k): v for k, v in model.visits.items()}
                )
                cases = [
                    {
                        "mask": mask,
                        "calls": calls,
                        "programs": [encode(s.verify(tasks[mask])) for s in solved],
                    }
                    for mask, (solved, calls) in enumerate(
                        zip(programs, counts, strict=True)
                    )
                ]
                groups.append(
                    {"p": p, "method": name, "visits": visits, "cases": cases}
                )
                print(p, name, sum(map(bool, programs)), sum(counts), len(visits))
    out = {
        "schema": "sv-sparse-1",
        "pinned": sha(LOCK),
        "sizes": SIZES,
        "search": SETTINGS,
        "groups": groups,
    }
    checked = audit(json.loads(canonical(out)))
    print("checked", len(checked), "method-task pairs")
    target = BUILD / "records"
    target.mkdir(exist_ok=False)
    for name, data in [("environment", env), ("programs", out)]:
        with (target / (name + ".json")).open("xb") as handle:
            handle.write(canonical(data))
        print(name, sha(target / (name + ".json")))


if __name__ == "__main__":
    main()
