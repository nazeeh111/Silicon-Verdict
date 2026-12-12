"""Partition a common stimulus by complete path and side-pin conditions."""

import argparse
import json
from pathlib import Path

from characterization.library import verify
from characterization.paired.search import describe
from characterization.toggle.audit import archive
from characterization.toggle.frame import OUT, enumeration, restore
from characterization.toggle.run import prepare_query
from manufacturing.comparison import ARMS, CORNERS
from manufacturing.records import digest, formatted, require

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1] / "build/crossmap"
MODES = ("area", "delay")
PINS = {
    "builds.json": "b76995d6ad1669612a09f943e175c3b4bb91a6bdc6d1d6e4d0aa596a405d9148",
    "lock.json": "7f60008ef48d69fa402cbe42611a1a2eec99f9120c0ba8950e0f70c585a8aa0b",
    "contrasts.csv": "911b4cc855087721429ee38555210177110dd1c7aef64cec2c9fbc666151efc4",
}
PLAN = "b7fd88afcb0259476a9e60814da6be3aa0d26e9f6f32caaae119af7d64e9406f"


def inputs(fetch=False):
    verify()
    require(digest((HERE / "plan.md").read_bytes()) == PLAN, "changed protocol")
    for f, h in PINS.items():
        require(digest((OUT / f).read_bytes()) == h, "changed disclosed input " + f)
    files = {mode: restore(mode, fetch) for mode in MODES}
    for mode, (rec, raw, sdc, spef, _) in files.items():
        expected = archive(mode)["implementation"]
        require(
            rec["physical"] is False
            and not rec["submission_allowed"]
            and all(
                rec[k] == expected[k]
                for k in (
                    "gds_sha256",
                    "tree",
                    "netlist",
                    "kit_tree",
                    "sdf_sha256",
                    "sdc_sha256",
                    "spef_sha256",
                )
            ),
            "different implementation",
        )
        require(
            digest(raw) == rec["netlist"]
            and digest(spef) == rec["spef_sha256"]
            and digest(sdc) == rec["sdc_sha256"],
            "raw files drift",
        )
    return files


def first(mask):
    require(mask > 0, "empty block")
    return (mask & -mask).bit_length() - 1


def fingerprint(mask):
    return digest(mask.to_bytes(8192, "little"))


def refine(mask, conditions):
    """Expose every possible varying case bit. Each answer is an exact bitset."""
    parts = [mask]
    for side in set(conditions):
        if side & mask in (0, mask):
            continue
        newer = []
        for m in parts:
            ones = m & side
            if ones:
                newer.append(ones)
            if ones != m:
                newer.append(m ^ ones)
        parts = newer
    require(sum(v.bit_count() for v in parts) == mask.bit_count(), "lost assignments")
    return sorted(parts, key=first)


def present(routes, net, lanes, bit, support):
    """Enumerate all case bits of this pin path, including constants."""
    for lane, item in zip(lanes, routes, strict=True):
        probe = describe(net, lane, bit, first(support), item)
        values = item[3]
        for wire in probe["side"].values():
            a, b, c = values[wire]
            require(
                (a ^ b) & support == 0 and support & c == support, "side not stable"
            )
            yield a


def labels(routes, net, lanes, bit, block, paths):
    out = []
    for lane, item in zip(lanes, routes, strict=True):
        v = describe(net, lane, bit, first(block), item)
        for pin, wire in v["side"].items():
            a, b, c = item[3][wire]
            expected = block if v["case"][pin] else 0
            require(
                (a & block) == (b & block) == expected and block & c == block,
                "nonuniform side class",
            )
        for w, edge, _, _ in v["path"]:
            a, b, _ = item[3][w]
            require(
                (a ^ b) & block == block and a & block == (block if edge else 0),
                "polarity",
            )
        code = digest(formatted(v))
        require(paths.setdefault(code, v) == v, "hash collision")
        out.append(code)
    return out


def census(files, masks=None):
    paths = {key: {} for key in MODES}
    generators = [enumeration(files[key][1], files[key][-1]) for key in MODES]
    groups = []
    for original, alternate in zip(*generators, strict=True):
        arm, bit, lanes, changed, area_n, area, a_net = original
        require(
            original[:4] == alternate[:4] and ARMS[arm] == lanes,
            "inconsistent output set",
        )
        delay_n, delay, d_net = alternate[4:]
        used = 0
        raw_count = 0
        rows = []
        for l, qa in area:
            for r, qd in delay:
                common = l & r
                if not common:
                    continue
                raw_count += 1
                conditions = [
                    *present(qa, a_net, lanes, bit, common),
                    *present(qd, d_net, lanes, bit, common),
                ]
                for block in refine(common, conditions):
                    require(not block & used, "overlapping classes")
                    used |= block
                    if masks is not None:
                        identity = (arm, bit, first(block))
                        require(identity not in masks, "nonunique stimulus")
                        masks[identity] = block
                    rows.append(
                        {
                            "word": first(block),
                            "words": block.bit_count(),
                            "sha256": fingerprint(block),
                            "area": labels(qa, a_net, lanes, bit, block, paths["area"]),
                            "delay": labels(
                                qd, d_net, lanes, bit, block, paths["delay"]
                            ),
                        }
                    )
        groups.append(
            {
                "arm": arm,
                "bit": bit,
                "changed": changed,
                "area": area_n,
                "delay": delay_n,
                "joint": used.bit_count(),
                "joint_sha256": fingerprint(used),
                "before_refinement": raw_count,
                "classes": sorted(rows, key=lambda r: r["word"]),
            }
        )
    require(len(groups) == 32, "incomplete output census")
    return groups, paths


def queries(paths):
    queue = {}
    links = {}
    for key, desc in paths.items():
        lookup = {}
        for c in CORNERS:
            script = prepare_query(desc, c)
            tag = digest(script.encode())
            existing = queue.setdefault(tag, (desc, script))
            require(
                existing[0]["path"] == desc["path"]
                and existing[0]["case"] == desc["case"]
                and existing[1] == script,
                "ambiguous query",
            )
            lookup[c] = tag
        links[key] = lookup
    return queue, links


def counts(groups, paths):
    result = {}
    for key in ARMS:
        lines = [r for r in groups if r["arm"] == key]
        require(len(lines) == 8, "incomplete arm")
        metrics = {
            q: sum(r[q] for r in lines)
            for q in ("changed", "area", "delay", "joint", "before_refinement")
        }
        result[key] = {**metrics, "classes": sum(len(r["classes"]) for r in lines)}
    print(json.dumps(result, indent=2), flush=True)
    for mode in MODES:
        queue, _ = queries(paths[mode])
        prev = set(archive(mode)["paths"])
        print(
            mode,
            len(queue),
            "distinct queries",
            len(set(queue) & prev),
            "previously reported",
            len(formatted(paths[mode])),
            "path bytes",
            flush=True,
        )
    print("total group bytes", len(formatted(groups)), flush=True)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    opts = p.parse_args()
    files = inputs(opts.fetch)
    groups, paths = census(files)
    counts(groups, paths)
    BASE.mkdir(parents=True, exist_ok=True)
    (BASE / "groups.json").write_bytes(formatted(groups))
    for mode in MODES:
        (BASE / (mode + "-paths.json")).write_bytes(formatted(paths[mode]))
