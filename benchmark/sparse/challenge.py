"""Challenge the annotation reader with single changes in a real routed circuit."""

from asic.recurrence import archives
from benchmark.product import io

from . import choices, leaves, reports
from .program import need

REV = "0876e022ed9107a822ba3956b87530395e5dac86"
RUN = "51631288817"


def cases(data):
    prefix = "left/"
    text = data[prefix + "routed.spef"]
    index = reports.one(r"^(\*\d+) clkload0$", text)
    return [
        (
            "connected output",
            "routed.v",
            "clkload0 (.A(clknet_3_1__leaf_clk));",
            "clkload0 (.A(clknet_3_1__leaf_clk), .Y(s));",
        ),
        (
            "replacement cell",
            "routed.v",
            "sg13cmos5l_inv_1 clkload0",
            "sg13cmos5l_buf_2 clkload0",
        ),
        ("missing pin", "routed.def", "( clkload0 A )", ""),
        ("wrong extraction", "routed.spef", f"*I {index}:A I", f"*I {index}:Y O"),
        (
            "partial annotation",
            "tt-annotation.rpt",
            "Found 0 partially",
            "Found 1 partially",
        ),
        ("signal instead of load", "ff-annotation.rpt", "clkload0/Y", "bankX3/Q"),
        (
            "clock not driven",
            "routed.v",
            "clkbuf_0_clk (.X(clknet_0_clk),\n    .A(clk));",
            "clkbuf_0_clk (.X(clknet_0_clk),\n    .A(rstn));",
        ),
        (
            "wrong total",
            "route.log",
            "Dummy loads inserted 6",
            "Dummy loads inserted 5",
        ),
    ]


def challenge(data):
    baseline = reports.placed(data, "left", 0, 0)
    expected = leaves.assess(data, "left", baseline)
    need(
        len(expected["paths"]) == 6 and not expected["issues"] and baseline["issues"],
        "wrong control status",
    )
    artificial = {**baseline, "issues": baseline["issues"] + ["drc", "ff-hold"]}
    need(
        leaves.assess(data, "left", artificial)["issues"] == ["drc", "ff-hold"],
        "unrelated exclusions relaxed",
    )
    changes = {}
    for name, filename, before, after in cases(data):
        path = "left/" + filename
        need(data[path].count(before) == 1, "mutation target " + name)
        edited = {**data, path: data[path].replace(before, after)}
        result = leaves.assess(edited, "left", baseline)
        need("clock-load-audit" in result["issues"], "unnoticed mutation " + name)
        changes[name] = result["reason"]
    return changes


if __name__ == "__main__":
    _, files = archives.seal(RUN, REV, "process-sparse-route0")
    _, original = io.decode(
        "route0", "p0m0-direct", files[choices.PREFIX + "p0m0-direct.json"]
    )
    for event, msg in challenge(original).items():
        print(event, "rejected", msg)
