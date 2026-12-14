"""Store deterministic text-only audit artifacts. No archived programs run here."""

import json
import os
import subprocess
import zlib
from base64 import b64decode, b64encode

from .sources import LABELS, WORK, dump, need, put, sha

RECORDS = WORK / "records"
MAX = 96 * 1024**2


def run(folder, args, log, timeout=900, **extras):
    with (folder / log).open("xb") as f:
        result = subprocess.run(
            args,
            check=False,
            stdout=f,
            stderr=subprocess.STDOUT,
            cwd=folder,
            env={**os.environ, **extras},
            timeout=timeout,
        )
    text = (folder / log).read_text(errors="replace")
    if result.returncode:
        raise RuntimeError(f"{log} exited {result.returncode}\n{text[-1000:]}")
    return text


def filename(stage, label):
    need(
        stage in ("logic", "mapped", "placed") and label in LABELS,
        "unregistered capture",
    )
    return stage + "-" + label + ".json"


def encode(stage, label, book, files):
    raw = json.dumps(
        files, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode()
    need(0 < len(raw) <= MAX, "raw file set too large")
    return dump(
        {
            "stage": stage,
            "label": label,
            "record": book,
            "sha256": sha(raw),
            "size": len(raw),
            "payload": b64encode(zlib.compress(raw, 6)).decode("ascii"),
            "physical": False,
            "approved": False,
        }
    )


def decode(stage, label, buf):
    raw = json.loads(buf)
    need(
        raw["physical"] is raw["approved"] is False
        and raw["stage"] == stage
        and raw["label"] == label
        and type(raw["size"]) is int
        and 0 < raw["size"] <= MAX,
        "record header",
    )
    tool = zlib.decompressobj()
    body = tool.decompress(b64decode(raw["payload"], validate=True), raw["size"] + 1)
    need(
        tool.eof
        and not (tool.unused_data or tool.unconsumed_tail)
        and len(body) == raw["size"]
        and sha(body) == raw["sha256"],
        "corrupted record",
    )
    contents = json.loads(body)
    need(
        isinstance(contents, dict)
        and all(isinstance(v, str) for v in contents.values()),
        "text archive",
    )
    return raw["record"], contents


def capture(stage, label, root, source, ok=True, error=None):
    # Omit third-party input copies. Verify the executed bytes against the source manifest.
    need((root / "dut.v").read_bytes() == source.encode(), "input HDL drift")
    files = {}
    for path in sorted(root.rglob("*")):
        if (
            path.is_file()
            and path != root / "dut.v"
            and path.suffix
            in (
                ".ys",
                ".json",
                ".log",
                ".sv",
                ".v",
                ".spef",
                ".sdc",
                ".tcl",
                ".def",
                ".pcf",
                ".rpt",
            )
        ):
            files[path.relative_to(root).as_posix()] = path.read_bytes().decode(
                "utf8", "replace"
            )
    meta = {"source": sha(source.encode()), "success": ok, "error": error}
    body = encode(stage, label, meta, files)
    dest = RECORDS / filename(stage, label)
    put(dest, body)
    return decode(stage, label, dest.read_bytes())
