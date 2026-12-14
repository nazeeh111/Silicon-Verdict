"""Build a data-only offline UART reader from the checked signals and replies."""

import argparse
import json

if __package__:
    from . import decode
else:
    import decode

check, digest, require = decode.check, decode.digest, decode.require

OUTPUT = decode.BASE.parents[1] / "docs/feedback/serial-data.js"


def data():
    examples = decode.inspect()
    panels = {}
    for name in ("legacy", "dsp"):
        hosts = {}
        rows = None
        for host in check.IMAGES:
            blob, record = check.check_host(host, name)
            if rows is not None:
                require(rows == blob, "host responses disagree")
            rows = blob
            hosts[host] = record["files"][check.design.image(name)]
        pairs = [
            [d["request_hex"], d["reply_hex"]]
            for d in map(json.loads, rows.splitlines())
        ]
        vc = decode.BASE.parent / "vc709/simulation" / (name + ".json")
        require(json.loads(vc.read_bytes()) == pairs, "different VC709 replay")
        panels[name] = {"images": hosts, "requests": pairs}
    return {
        "schema": "sv-serial-view-1",
        "trace": examples,
        "examples": panels,
        "approved": False,
        "physical": False,
    }


def render():
    body = json.dumps(data(), sort_keys=True, separators=(",", ":"), allow_nan=False)
    return (
        "// Generated from fpga/scope/export.py\n"
        + "globalThis.SV_SERIAL="
        + body.replace("<", "\\u003c")
        + ";\n"
    ).encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    raw = render()
    if args.write:
        OUTPUT.write_bytes(raw)
    require(OUTPUT.read_bytes() == raw, "serial display differs")
    print(digest(raw), len(raw), "bytes, 82 transactions and 3 complete pin replays.")
