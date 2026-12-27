"""Write the p4v3 alternating-channel timing table on standard output."""

import json
import sys

from . import cases


def render():
    t, a, b, _ = cases.load()["remaining"]["pooled"]["p4v3"]
    names = {k: k.split("-", 1)[1] for k in t}
    return (
        json.dumps(
            {
                "first": names[a],
                "second": names[b],
                "period_fs": {names[k]: v for k, v in t.items()},
                "groups": {
                    names[k]: ["XY"[(row + col) % 2] for col in range(6)]
                    for row, k in enumerate(t)
                },
                "error_fs": {"X": [-10000, 10000], "Y": [-10000, 10000]},
            },
            indent=2,
        )
        + "\n"
    ).encode()


if __name__ == "__main__":
    sys.stdout.buffer.write(render())
