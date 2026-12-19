"""Audit the hold-repair correction against the earlier, discarded batches."""

import argparse
import json
from collections import Counter

from manufacturing.records import REPOSITORY, digest, require, tree

from . import evidence, issue

FIRST = {
    "add-16": ("50524560409", "85e58cfcc4d12818585950b7bdb95cc248e547ad", 0),
    "add-40": ("50525091288", "3935ec65699bb1be338ae1f17bb41203d7e01c04", 0),
    "add-72": ("50524592134", "8bd2cdebcbe2379ce78a13923e98674c6671754c", 20),
    "cin-32": ("50524573838", "f882cfee32e8ba9dec2aebd9262f93d2c81737a3", 0),
    "cin-64": ("50525077826", "0e11ce1a4ec757956e267b1d3ca4b44a0536ca80", 18),
}


def compare(records, download=False):
    seen = Counter()
    board = issue.read()
    for task, (run, commit, missing) in FIRST.items():
        old = tree(commit, download)
        receipt = json.loads(old.pop("manifest.json"))
        old.pop("README.md")
        require(
            receipt["html_url"] == REPOSITORY + "/actions/runs/" + run
            and receipt["conclusion"] == ("failure" if missing else "success")
            and receipt["path"] == ".github/workflows/reproduce.yml"
            and {k: digest(v) for k, v in old.items()} == receipt["files"],
            "first run",
        )
        source = records[task]["basis"]
        pin, new = evidence.certified(source["run"], source["git"], "prior", download)
        require(pin == source and set(old) == set(new), "repeat coverage")
        failed = 0
        for k in sorted(new):
            before = json.loads(old[k])["info"]
            after = json.loads(new[k])["info"]
            t = after["task"]
            role = after["stage"]
            require(
                t
                == before["task"]
                == board["tasks"][task]["decisions"][t["method"]]["task"]
                and role == before["stage"]
                and before["side"] == after["side"]
                and after["success"] is True
                and k == evidence.name(t, role, after["side"]),
                "wrong comparison",
            )
            if before["success"]:
                # This compares complete stored observations, not wall times or tool banners.
                require(after["result"] == before["result"], "observation drift")
                seen[role] += 1
            else:
                require(
                    role == "asic" and "RSZ-0060" in before["error"],
                    "unexpected initial failure",
                )
                _, capture = evidence.inspect_run.unpack(old[k])
                log = capture[after["side"] + "/route.log"]
                require(
                    "[ERROR RSZ-0060] Max buffer count reached." in log,
                    "different interruption",
                )
                failed += 1
                seen["recovered"] += 1
        require(failed == missing, "failed count")
        print(task, len(new) - failed, "unchanged", failed, "completed", flush=True)
    require(dict(seen) == {"fpga": 56, "asic": 74, "recovered": 38}, "cohort")
    return dict(seen)


if __name__ == "__main__":
    from . import seal

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    data, _ = seal.read()
    print(compare(data, args.fetch))
