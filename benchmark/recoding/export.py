"""Deterministically bind the offline SV3 comparison view to both public runs."""
import argparse
import json

from audit import DATA, HERE, ROOT, group, receipts, SEEDS

TARGET = ROOT / "docs/recoding/data.js"


def export():
    receipts()
    plan = json.loads((DATA / "lock.json").read_bytes())
    model = json.loads((HERE / "choices.json").read_bytes())
    s = json.loads((DATA / "summary.json").read_bytes())
    table = {}
    for task, rows in group([DATA / "routes.csv"]).items():
        r = plan["tasks"][task]
        scored = model["tasks"][task]
        table[task] = dict(x=r["x"], y=r["y"], picks=r["picks"], reference=r["reference_alternative"],
                           formats={m:dict(periods=[int(v[n]) for n in ("route_ps",*SEEDS)],
                                            cone=v["cone_sha256"], ticks=int(v["ticks"]),
                                            depth=int(v["depth"]), lut=int(v["lut"]))
                                    for m,v in rows.items()},
                           rotations=[dict(prompt=p["prompt"], scores=p["logits"], pick=p["pick"],
                                           letter=p["top_letter"]) for p in scored["replies"]])
    blob = dict(evidence=s["evidence"], device_tested=False, tasks=table,
                intervals={k:r["bootstrap_95_pp"] for k,r in s["selectors"].items()})
    return ("window.SV_RECODING="+json.dumps(blob, separators=(",",":"))+";\n").encode()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--check", action="store_true")
    data = export()
    if p.parse_args().check:
        if TARGET.read_bytes() != data:
            raise ValueError("outdated selector view")
        print("SV3 explorer uses recorded features, model choices and route estimates")
    else:
        TARGET.write_bytes(data)
