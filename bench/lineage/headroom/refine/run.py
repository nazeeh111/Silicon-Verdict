"""Execute only the two specified stimuli with the selected numerical settings."""

import argparse
from concurrent.futures import ThreadPoolExecutor

from characterization.transient import simulator
from manufacturing.records import require

from ...aperture import simulate
from ...capture.run import expected
from . import protocol as p


def run(key, fetch, verify_only):
    assigned = p.fixed()
    table, inputs = p.generate(fetch)
    require(table == assigned and key in p.NEW, "unregistered input")
    if verify_only:
        return
    tools = simulator.tools()
    dest = simulator.OUT / "refine"
    dest.mkdir(parents=True, exist_ok=False)
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [
            pool.submit(
                simulate.solve,
                f"refine-{code}-{key}",
                txt,
                meta,
                code,
                tools,
                truth=expected,
                output=dest,
            )
            for code, (txt, meta, _) in inputs[key].items()
        ]
        for job in jobs:
            job.result()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("setting", choices=p.NEW)
    cli.add_argument("--check", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    run(args.setting, args.fetch, args.check)
