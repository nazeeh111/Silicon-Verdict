"""Re-read both SAT solver transcripts and the joint simulation receipt."""

import argparse
import gzip
import json

if __package__:
    from . import decode, formal
else:
    import decode
    import formal

from asic.recurrence import archives
from manufacturing.records import digest, require

HERE = decode.BASE / "linux"
LOCK = "6a8d12446f2876198f059a4afc94371e7bfccdd04f695b9beed57942f31befff"


def audit(raw=False, fetch=False):
    data = (HERE / "fpga-scope.json").read_bytes()
    require(digest(data) == LOCK, "changed build")
    source = json.loads(data)
    manifest = archives.check(source, "fpga-scope")
    result = decode.inspect()
    reference = (HERE / "record.json").read_bytes()
    solver = gzip.decompress((HERE / "proof.rpt.gz").read_bytes())
    files = {
        "audit/fpga-scope/raw/record.json": reference,
        "audit/fpga-scope/proof.rpt": solver,
    }
    require(
        {k: digest(b) for k, b in files.items()} == manifest["files"]
        and decode.BINDING == result["record"] == digest(reference)
        and reference == (decode.TRACE / "record.json").read_bytes(),
        "different signals or reports",
    )
    if raw or fetch:
        require(
            archives.raw(source, "fpga-scope", fetch) == files, "public Git receipt"
        )
    native = gzip.decompress((decode.BASE / "proof.log.gz").read_bytes())
    require(digest(native) == formal.LOG and solver != native, "log identities")
    require(
        formal.check(solver.decode())
        == formal.check(native.decode())
        == (4_542_406, 12_575_514),
        "different problem sizes",
    )
    print(
        source["pin"]["commit"],
        "Two distinct SAT logs. Identical receiver, RTL and decoded pin trace hashes.",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    audit(args.raw, args.fetch)
