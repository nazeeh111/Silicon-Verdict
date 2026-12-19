"""Audit the stored, clipped mask measurements. No OAS or network by default."""

import argparse
from itertools import product

from asic.recurrence import archives
from manufacturing.panels.carrier import inputs as carrier
from manufacturing.records import digest, formatted, require

from . import grid, observe
from . import inputs as src

COARSE = "e528fc7c851f7599766b70031439566028f3df97"
FINE = "d579a8766287352bdb29f657eb7a2093640dbf3e"
BASE = src.HOME / "records"
PREFIX = "audit/wrapper/reports/"
TILE = carrier.W * carrier.H
SIDE = 800000
LOCAL = SIDE**2
LIMITS = {
    "26b": "0abdb8116440830972edf2fba8587b5eccd3b4ae8e974037591bb1949b2db06e",
    "27a": "834492d0ee0bbdfd486a6047c5a02192ea344db1893054ea5d58dcdff163aa80",
}
OAS = "2e0f7ffc979e401ffcd457e48640dcb5b7db991a775b50e71315892ed2c92e99"
SHUTTLE = "c9aa74bc7889fa31fc61ae664d55002c69229b74b721edc44c5bd0ba5335ba2a"


def stage(role, fine=False):
    require(role in src.OPTIONS, "role")
    return (
        "process-layout-"
        + ("archive" if role == "26b" else "staging")
        + ("-map" if fine else "")
    )


def source(role):
    if role == "26b":
        return {
            "repo": src.OLD,
            "revision": src.RELEASE,
            "format": "oas",
            "sha256": src.OAS,
        }
    return {
        "repo": src.REPO,
        "revision": src.HEAD,
        "format": "oas",
        "run": src.RUN,
        "sha256": OAS,
        "index_sha256": SHUTTLE,
        "archives": [list(src.GEOM), list(src.META)],
    }


def receipt(role, pin, raw, fetch, fine=False):
    kind = stage(role, fine)
    folder = BASE / role
    file = role + ("-map" if fine else "") + ".json"
    require(digest((folder / (kind + ".json")).read_bytes()) == pin, "unrecognized job")
    entries, record = archives.read(kind, [file], prefix=PREFIX, root=folder)
    m = record["manifest"]
    data = entries[file]
    require(
        m["head_sha"] == (FINE if fine else COARSE)
        and m["files"] == {PREFIX + file: digest(formatted(data))}
        and data["physical"] is data["approved"] is data["project_present"] is False
        and data["role"] == role
        and data["source"] == source(role),
        "source provenance",
    )
    if raw or fetch:
        archives.raw(record, kind, fetch)
    return data


def material(values, total):
    require(
        len(values) == 5 and all(type(n) is int and 0 <= n <= total for n in values),
        "material range",
    )
    drawn, fill, slits, net, union = values
    require(
        slits == 0 and net == drawn and union == net + fill,
        "unexpected slit or overlap in this measurement",
    )


def catalog(role, raw=False, fetch=False):
    obj = receipt(role, LIMITS[role], raw, fetch)
    require(
        obj["schema"] == "sv-public-wrapper-areas-1"
        and obj["evidence"] == "external_layout"
        and digest(formatted(obj)) == grid.LOCK[role],
        "role",
    )
    obs = obj["measurements"]
    w, h = observe.TARGET[role]
    area = w * h
    die = [0, 0, w, h]
    require(
        obs["nominal"] == die
        and obs["dbu_nm"] == 1
        and obs["columns"] == list(observe.NAMES)
        and obs["top"] == ("TT2609" if role == "26b" else "TT2701")
        and obs["boundaries"]
        == [
            {"purpose": label, "box": die, "nm2": area, "count": 1}
            for label in ("39/4", "extent")
        ],
        "ambiguous denominator",
    )
    blocks = {}
    for box, v in obs["tiles"]:
        material(v, observe.area(box))
        require(tuple(box) not in blocks, "duplicate partition")
        blocks[tuple(box)] = v
    require(
        list(blocks) == list(map(tuple, observe.partition(die)))
        and sum(map(observe.area, blocks)) == area
        and list(map(sum, zip(*blocks.values(), strict=True))) == obs["totals_nm2"],
        "incomplete partition",
    )
    material(obs["totals_nm2"], area)
    windows = {}
    for q, v in obs["windows"]:
        x, y, u, t = q
        require(
            (x, y) not in windows
            and 0 <= x < u <= w
            and 0 <= y < t <= h
            and x + SIDE == u
            and y + SIDE == t
            and x % 400000 == y % 400000 == 0,
            "invalid window",
        )
        material(v, LOCAL)
        parts = [
            blocks[a, b, a + 400000, b + 400000]
            for a, b in product((x, x + 400000), (y, y + 400000))
        ]
        require(
            list(map(sum, zip(*parts, strict=True))) == v,
            "direct and component areas differ",
        )
        windows[x, y] = v[-1]
    require(len(windows) == (w // 400000 - 1) * (h // 400000 - 1), "window coverage")
    positions = obs["coordinates"]
    require(
        {k: q for k, (q, _) in positions.items()} == observe.positions(role),
        "coordinate set",
    )
    sites = {tuple(q): v for q, v in positions.values()}
    require(len(sites) == len(positions), "repeated position")
    for v in sites.values():
        material(v, TILE)
    actual = {}
    for q, v in obs["macros"]:
        x, y, u, t = q
        require(
            0 <= x < u <= w
            and 0 <= y < t <= h
            and (u - x, t - y) == (carrier.W, carrier.H)
            and tuple(q) not in actual
            and (not sites or sites.get(tuple(q)) == v),
            "unmatched macro",
        )
        material(v, TILE)
        actual[tuple(q)] = v
    require(obs["members"]["202080x154980"] == len(actual), "member count")
    return obs


def summary(values, denom):
    rows = list(values)
    if not rows:
        return None
    return {
        "count": len(rows),
        "min_nm2": min(rows),
        "max_nm2": max(rows),
        "area_nm2": denom,
        "below_35": sum(a * 100 < 35 * denom for a in rows),
        "below_25": sum(4 * a < denom for a in rows),
        "above_75": sum(4 * a > 3 * denom for a in rows),
    }


def recount(role, raw=False, fetch=False):
    obs = catalog(role, raw, fetch)
    return {
        "nominal_nm2": observe.area(obs["nominal"]),
        "totals_nm2": obs["totals_nm2"],
        "blocks": len(obs["tiles"]),
        "members": sum(obs["members"].values()),
        "windows": summary((v[-1] for q, v in obs["windows"]), LOCAL),
        "macros": summary((v[-1] for q, v in obs["macros"]), TILE),
        "positions": summary((v[-1] for q, v in obs["coordinates"].values()), TILE),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw", action="store_true")
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--record", action="store_true")
    a = p.parse_args()
    result = {
        "schema": "sv-wrapper-counts-1",
        "physical": False,
        "approved": False,
        "project_present": False,
        "records": {k: recount(k, a.raw, a.fetch) for k in src.OPTIONS},
    }
    target = BASE / "totals.json"
    body = formatted(result)
    if a.record:
        require(a.raw or a.fetch, "raw input required to record")
        with target.open("xb") as f:
            f.write(body)
    require(body == target.read_bytes(), "wrapper summaries changed")
    print("Audited totals", digest(body))
