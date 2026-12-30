"""Execute only synthesis and the fixed serial checks, with resumable per-design inputs."""

import argparse
from concurrent.futures import ThreadPoolExecutor

from design import METHODS, WORK, code, draw, need, prepare_one, sha


def prepare(args):
    a, b, m = args
    target = WORK / code(a, b, m)
    data = prepare_one((a, b), m)
    return (target.name, len(data["cells"]), sha((target / "map.json").read_bytes()))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--jobs", choices=(1, 2, 3, 4), default=1, type=int)
    args = cli.parse_args()
    jobs = [(a, b, m) for a, b in draw() for m in METHODS]
    need(len(set(jobs)) == 88, "missing job")
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for i, result in enumerate(pool.map(prepare, jobs), 1):
            print(i, *result, flush=True)
