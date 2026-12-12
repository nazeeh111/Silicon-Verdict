"""Read the pinned engineering build from the public Tiny Tapeout workflow."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil

from library import HERE, ROOT, FIVE

TOP = "tt_um_silicon_verdict"
REVISION = "2cad3b5ef0466ac8a673bc683526af39f390d2d0"
RECEIPT = "2c162310f78ade9ed62de24ebaae37e77a7d4113"
SHUTTLE = ROOT / ".work/foundry/first"
FILES = {
    "submission/"
    + TOP
    + ".gds": "2420f5979e00ac5a9b0017930103a6115a1c62b1ce7df2fee0bcdacdedb97b31",
    "submission/"
    + TOP
    + ".v": "c0307b3c8f2ba74a93dc912bf55e5803f0d09f998945a90d7a906c99ebdf2006",
    "submission/"
    + TOP
    + ".nom.spef": "a8c698b4cc07d824a6e782f284d139d0c434cde2eea264f5f89bf36344b27949",
    "submission/"
    + TOP
    + ".oas": "818dc8ad21da94b8d0ca57d0bbdb01a980cc7b20a51dfaddd1ce810d97d1bc5b",
    "submission/"
    + TOP
    + ".lef": "2efd9bc426eb4c3c0742d6df8d0e06a7816b044b2322b101ebc7d7a49002dd55",
    "submission/commit_id.json": "37c4100ccedc824fc8615b88a9d6fc70cfb1428408aa4f5d8aa59ef3f2a88c66",
    "submission/pdk.json": "073c0106a38e13ebae26ec97a477faea6e7ff44a6f33b669ac3104c765c4e8b2",
    "submission/resolved.json": "33f936d1fd3d99fac9bc7cdbb93bc920382f95a9a6dd69363f6090558011a849",
    "submission/stats/metrics.csv": "9313887092c72e5bf8a05a035e932fc0e2f367dfe85c07684096d0bc2768890a",
    "submission/stats/synthesis-stats.txt": "f527d1d6635b79b722f2973385fe5215dfa6e72db4d1968af4a1041cdd2afc5f",
    "final/sdc/"
    + TOP
    + ".sdc": "35057bd12424dc984af9a7323d3705e4fe84166700196c6d821c659d9bc2c11a",
    "final/def/"
    + TOP
    + ".def": "fa21551bbcb5669de447fa090dc04b82f389a764d8025763ab95b487ee71a7ca",
    "final/metrics.json": "f85a3eca610b0bab9cce288aa4570962655327713d6dab41cdc7f1b6fe2d3bb0",
}


def validate(folder=SHUTTLE):
    for name, value in FILES.items():
        path = folder / name
        if path.is_symlink() or sha256(path.read_bytes()).hexdigest() != value:
            raise ValueError("shuttle artifact mismatch " + name)
    config = json.loads((folder / "submission/pdk.json").read_text())
    build = json.loads((folder / "submission/commit_id.json").read_text())
    if config["PDK_VERSION"] != FIVE["commit"] or build["commit"] != REVISION:
        raise ValueError("unexpected build")
    return registers((folder / "submission" / (TOP + ".v")).read_text())


def registers(netlist):
    """Only the verified Yosys/OpenROAD net naming grammar for this design."""
    pairs = re.findall(r"\bsg13cmos5l_dfrbpq_1\s+(\w+)\s*\(([^;]+)\);", netlist)
    if len(pairs) != 392:
        raise ValueError("wrong register census")
    groups = {}
    for n in range(15):
        groups[f"lane_{n}.sampled"] = f"capture_{n:02d}"
        groups[f"lane_{n}.a_q"] = f"launch_{n:02d}"
        if n:
            groups[f"lane_{n}.b_q"] = f"launch_{n:02d}"
    groups.update({k: "inputs" for k in ["a0", "b0", "a1", "b1"]})
    groups["edges"] = "counter"
    missing = {f"{k}[{b}]": v for k, v in groups.items() for b in range(8)}
    labels = {}
    for reg, body in pairs:
        pins = re.findall(r"\.(\w+)\(([^()]*)\)", body)
        if len(pins) != 4 or set(dict(pins)) != {"Q", "D", "CLK", "RESET_B"}:
            raise ValueError("register pins")
        q = dict(pins)["Q"].strip().lstrip("\\")
        if reg in labels or q not in missing:
            raise ValueError("extra or shared register " + reg)
        labels[reg] = missing.pop(q)
    if missing:
        raise ValueError("missing state")
    return labels


def stage(dest):
    labels = validate()
    dest.mkdir(exist_ok=True, parents=True)
    for ext, name in [(".v", "study.v"), (".nom.spef", "study.spef")]:
        shutil.copyfile(SHUTTLE / "submission" / (TOP + ext), dest / name)
    shutil.copyfile(SHUTTLE / "final/sdc" / (TOP + ".sdc"), dest / "design.sdc")
    (dest / "registers.json").write_text(json.dumps(labels, sort_keys=True) + "\n")
    return dest


if __name__ == "__main__":
    regs = validate()
    print("Verified", len(FILES), "public artifact hashes and", len(regs), "registers")
    print(dict(sorted(Counter(regs.values()).items())))
