"""Compile the archived adder and feedback paths into the ordinary user format.

This is the only data adapter. The planner and the independent checker import
no project-specific code. A CSV can be generated in memory or passed to any tool.
"""

import csv
import io

from .records import FIELDS, ps, require


def encode(rows):
    s = io.StringIO(newline="")
    writer = csv.writer(s, lineterminator="\n")
    writer.writerow(FIELDS)
    writer.writerows(rows)
    return s.getvalue().encode()


def adder(depth=108, corner="tt"):
    from asic.carrytile.early import records
    from bench.carrytile.orders import replay

    values = records.read()
    orders = replay.ORDERS
    require(depth in (108, 112) and corner in replay.CORNERS, "unknown adder panel")
    pair = [values[f"{m}-b{depth}", corner] for m in orders]
    timing = {
        (order + "-f8", corner, u, c, lane, i, e): pair[j]["sums"][lane][u][c][e][i]
        for j, order in enumerate(orders)
        for u in range(2)
        for c in range(2)
        for lane in range(2)
        for i in range(32)
        for e in range(2)
    }
    for n, _, _, periods, bits, a, q, c, k, stored, selectors in replay.rows(
        timing, 8, corner, "encode"
    ):
        before = (a + q + c) & replay.MAX
        after = (a + q + 1 - c) & replay.MAX
        stimulus = f"a{a:08x}-q{q:08x}-c{c}"
        case = f"c{c}-k{k:02d}-q{q:08x}"
        for j, layout in enumerate(pair):
            run = ["direct-first", "neural-first"][j]
            meta = (stimulus, n, ps(layout["hold_slack_fs"]), run)
            mask = selectors[j] >> 4
            bypass = layout["bypass"][mask][c]
            for l in range(2):
                pos = 2 * j + l
                method = ("direct", "neural")[l ^ j]
                bit = bits[pos]
                inverted = int(not selectors[j] & (4 << l))
                require((stored[pos] ^ (255 if inverted else 0)) == q, "preload decode")
                require(
                    periods[pos]
                    == layout["sums"][l][inverted][c][(before >> bit) & 1][bit]
                    and (c ^ ((mask >> l) & 1)) == ((before >> bit) & 1),
                    "target or bypass direction",
                )
                yield (
                    case,
                    run,
                    f"sum{l}",
                    method,
                    ps(periods[pos]),
                    bit,
                    hex(stored[pos]),
                    hex(before),
                    hex(after),
                    *meta,
                )
            controls = {
                "background": layout["control_fs"],
                "bypass0": max(bypass[:32]),
                "bypass1": max(bypass[32:]),
            }
            for key, value in controls.items():
                yield (
                    case,
                    run,
                    key,
                    "control",
                    ps(value),
                    None,
                    None,
                    None,
                    None,
                    *meta,
                )


def feedback(pair="signed"):
    """Every supported word and bit. The three corners share one case reward."""
    from bench.fourpair import raw
    from firmware.fourway import POSITIONS

    arms = {"signed": ("signed", "direct"), "binary": ("binary", "skew")}
    require(pair in arms, "unknown feedback comparison")
    target, table = raw.grid()
    for case, slots in sorted(table.items()):
        word, bit = map(int, case[1:].split("-"))
        a, q = word % 256, word // 256
        launch = (a * 21 + q * 25) % 256
        after = (a * 21 + launch * 25) % 256
        require(
            (q ^ launch).bit_count() == 1 and ((after ^ launch) >> bit) & 1,
            "launch witness",
        )
        for (layout, corner), delays in sorted(slots.items()):
            run = corner + "-" + layout
            meta = (f"a{a:02x}-q{q:02x}", 1, None, corner)
            for i, period in enumerate(delays):
                method = raw.NAMES[POSITIONS[layout][i]]
                if method in arms[pair]:
                    yield (
                        case,
                        run,
                        f"lane{i + 6}",
                        method,
                        ps(period),
                        bit,
                        hex(launch),
                        hex(launch),
                        hex(after),
                        *meta,
                    )
            limit = target[layout]["static"][corner]["ceiling_fs"]
            yield (
                case,
                run,
                "monitor",
                "control",
                ps(limit),
                None,
                None,
                None,
                None,
                *meta,
            )
