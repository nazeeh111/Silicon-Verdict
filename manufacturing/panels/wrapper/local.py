"""Check each direct witness and every ordered two-site change budget."""

import argparse
import json
from itertools import permutations, product

from asic.recurrence import archives
from manufacturing.records import digest, formatted, require

from . import inputs as src
from . import observe, spots, sweep
from . import recount as rc

PINS = {
    "26b": "f4045d0dc6c7511b384fd1b06ad3ff5e4fd297207fffe4242aef90a87be8b006",
    "27a": "e6775bbb416df2c3f01b02dea33b3d6dc20c2af6f399eb8bcaf2a72540df4e99",
}
HEAD = "c5a27349722168c4fe9a35eaa94193526005e8cb"
TARGET = rc.BASE / "local.json"
INSERTS = {
    "four/original": 5026017600,
    "exchange4/original": 5074340475,
    "four/margin325": 10961593200,
    "four/margin420": 10883376625,
    "exchange4/margin420": 11065276850,
}
FLAGS = (
    "wire_overlap_nm2",
    "wire_contact",
    "fill_blocked",
    "fill_on_wire",
    "nonrectangular",
)


def read(role, fetch=False, raw=False):
    job = "process-layout-" + ("previous" if role == "26b" else "current") + "-direct"
    folder = rc.BASE / role
    file = role + "-direct.json"
    require(
        digest((folder / (job + ".json")).read_bytes()) == PINS[role],
        "receipt identity",
    )
    entries, pin = archives.read(job, [file], root=folder, prefix=rc.PREFIX)
    obj = entries[file]
    require(
        obj["physical"]
        is obj["approved"]
        is obj["project_present"]
        is obj["integrated"]
        is False
        and obj["role"] == role
        and obj["source"] == rc.source(role)
        and obj["schema"] == "sv-direct-mask-1"
        and obj["decision"] == digest(sweep.OUT.read_bytes())
        and obj["plan"] == digest((src.HOME / spots.SCOPE).read_bytes()),
        "unknown diagnostic",
    )
    require(
        pin["manifest"]["head_sha"] == HEAD
        and pin["manifest"]["files"] == {rc.PREFIX + file: digest(formatted(obj))},
        "job contents",
    )
    if raw or fetch:
        archives.raw(pin, job, fetch)
    return obj


def reclip(record, answer, omitted):
    require(
        set(record["windows"]) == {"interior", "exterior", "grid_min", "grid_max"},
        "witness set",
    )
    tested = {}
    for key, v in record["windows"].items():
        q = v["box"]
        require(q == spots.witness(answer, key), "wrong query")
        rc.material(v["values"], observe.area(q))
        area = v["regular"]
        x, y, r, t = q
        upper = sum(
            z
            for (a, b, c, d), z in omitted.values()
            if c > x and r > a and d > y and t > b
        )
        require(
            area == answer["extrema"][key][0]
            and area <= v["values"][-1] <= area + (v["omitted_area2"] + 1) // 2
            and v["omitted_area2"] <= upper,
            "different direct measurement",
        )
        tested[key] = {
            "area_nm2": v["values"][-1],
            "lower_nm2": area,
            "upper_nm2": area + (v["omitted_area2"] + 1) // 2,
            "box": q,
        }
    return tested


def witness(q):
    # For an arbitrary measurable set of removal, area can be varied
    # continuously by cutting the material with a vertical half-plane.
    limit = rc.LOCAL // 4
    need = max(0, q["upper_nm2"] - limit + 1)
    return {
        "to_fall_strictly_below_nm2": need,
        "sufficient_tiles": (need + rc.TILE - 1) // rc.TILE,
    }


def assess(slots, sites):
    require(len(slots) == 35 and set(slots) == set(sites), "site inventory")
    flags = {k: 0 for k in FLAGS}
    halo = (202080 + 10000) * (154980 + 10000) - rc.TILE
    budgets = {}
    for key, s in slots.items():
        expected, old = sites[key]
        require(
            s["site"] == expected
            and s["orientation"] == spots.ref.site(*map(int, key.split("/")))[2]
            and s["orthogonal_nm2"]
            <= s["before_nm2"]
            == old[4]
            <= s["before_upper_nm2"]
            and s["fixed_inside_nm2"] == 0
            and s["fill_outside_nm2"] <= halo
            and s["fill_removed_nm2"] == s["fill_outside_nm2"] + old[1]
            and s["own_drawing_nm2"] == old[0]
            and set(s["candidates"]) == set(INSERTS),
            "local frame " + key,
        )
        for name, r in s["candidates"].items():
            cost = r["change_nm2"]
            require(
                0 <= r["outside_nm2"] == s["fill_outside_nm2"] <= cost
                and r["after_nm2"] == r["insert_nm2"] == INSERTS[name]
                and cost == r["removed_nm2"] + r["added_nm2"]
                and r["added_nm2"] - r["removed_nm2"]
                == r["after_nm2"] - old[-1] - s["fill_outside_nm2"],
                "single-layer area " + key + " " + name,
            )
            upper = s["before_upper_nm2"] + r["insert_nm2"] + halo
            require(cost <= upper, "support exceeds its bound")
            budgets[key, name] = (cost, upper)
            for k in flags:
                flags[k] += int(bool(r[k]))
    options = {}
    for first, second in product(
        (k for k in INSERTS if k.startswith("four/")),
        (k for k in INSERTS if k.startswith("exchange4/")),
    ):
        values = []
        for a, b in permutations(sorted(slots), 2):
            x, y = budgets[a, first]
            z, t = budgets[b, second]
            values.append((x + z, y + t, a, b))
        high = max(values)
        worst = max(values, key=lambda v: v[1])
        options[first + " + " + second] = {
            "pairs": len(values),
            "min_change_nm2": min(values)[0],
            "max_change_nm2": high[0],
            "upper_nm2": worst[1],
            "max_pair": list(high[2:]),
            "upper_pair": list(worst[2:]),
            "within_one": sum(c <= rc.TILE for c, u, a, b in values),
            "within_two_by_bound": sum(u <= 2 * rc.TILE for c, u, a, b in values),
        }
    return {
        "positions": len(slots),
        "collar_nm2": halo,
        "flags": flags,
        "options": options,
    }


def summary(raw=False, fetch=False):
    original = json.loads(sweep.OUT.read_bytes())
    a, b = [read(m, fetch, raw) for m in ("26b", "27a")]
    require(not a["slots"], "different process")
    newer = original["separate_27a"]
    prior = reclip(a, original["original"]["26b"]["analysis"], {})
    current = reclip(
        b, newer, json.loads((rc.BASE / "27a/enclosure.json").read_bytes())["omitted"]
    )
    local = assess(b["slots"], spots.locations(rc.catalog("27a")))
    return {
        "schema": "sv-27a-direct-check-1",
        "approved": False,
        "integrated": False,
        "physical": False,
        "project_present": False,
        "old": prior,
        "current": current,
        "witness": witness(current["grid_min"]),
        "certified": newer["certified_tiles"],
        "substitutions": local,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--raw", action="store_true")
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    data = summary(args.raw, args.fetch)
    blob = formatted(data)
    if args.record:
        require(args.raw or args.fetch, "check archives first")
        with TARGET.open("xb") as f:
            f.write(blob)
    require(blob == TARGET.read_bytes(), "direct result changed")
    print("DIRECT", digest(blob), data["witness"])
    for k, v in data["substitutions"]["options"].items():
        print(k, v["max_change_nm2"], v["upper_nm2"], v["within_two_by_bound"])
