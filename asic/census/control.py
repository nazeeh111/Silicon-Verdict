"""Pass real archived pilot replies through the census reader before running it."""

import argparse
import json

from asic.accumulator.study import unpack
from asic.deployment import conditional as timing
from asic.deployment import panel, targets
from asic.recurrence import archives
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, require

from . import inputs, obtain


def verify(fetch=False):
    receipt = json.loads((timing.ROOT / (timing.KEY + ".json")).read_bytes())
    data = archives.raw(receipt, timing.KEY, fetch)
    replies = unpack(json.loads(data[timing.PREFIX + "probes.json"]))
    book = targets.check()
    original = inputs.read()
    obs = {}
    for s in panel.SIDES:
        obs[s] = {}
        cases = timing.requests(book, s)
        require(replies[s].keys() == cases.keys(), "incomplete pilot")
        for c in CORNERS:
            results = {}
            jobs = {}
            owners = {}
            frame = {}
            for tag, (path, text) in cases.items():
                if tag.split("-")[-2] != c:
                    continue
                uid = digest(text.encode())
                k = digest(inputs.encoded(path))
                require(original["paths"][s][k] == path, "different path")
                frame[k] = path
                jobs[uid] = (path, text)
                require(owners.setdefault(uid, [k]) == [k], "aliased path")
                body = replies[s][tag]
                require(results.setdefault(uid, body) == body, "unstable response")
            obs[s][c] = obtain.examine(
                {"paths": {s: frame}}, s, c, results, jobs, owners
            )
    out = obtain.controls(obs)
    require(out == {"flags": [], "settings": 600}, "unresolved control")
    print(out)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    verify(p.parse_args().fetch)
