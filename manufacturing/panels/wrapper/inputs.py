"""Read one existing public Tiny Tapeout layout for geometric comparison.

The acquisition never executes material from upstream archives. The layout
reader runs in a separate step without repository credentials.
"""

import argparse
import json
import subprocess
import sys
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from manufacturing.records import digest, formatted, require

HOME = Path(__file__).resolve().parent
WORK = HOME.parents[2] / "build" / "wrapper"
OUT = WORK / "reports"
RUN = 50244284152
REPO = "TinyTapeout/tinytapeout-ihp-27a"
HEAD = "8e9bd6dfdeb0b20350fbf483af4aee0241e705fd"
OLD = "TinyTapeout/tinytapeout-ihp-26b-foundry-submission"
RELEASE = "7051f47c67e9f31c6e9412aa0c93537aace6b71d"
OAS = "3cbd710da54f935c5896fb3715896cdfc5e179a53e672074f867e84278a493df"
SZ = 19578294
META = (
    17204488400,
    "shuttle_index",
    8828,
    "03bbca955a440f1f26f4cf786a9ceb0fbc6fb5e9e50efb252a9104c10be3dd4f",
)
GEOM = (
    17204643251,
    "foundry_submission",
    53556673,
    "83a8d40cd2f9beed7085bce11fe810aac2c8915ab285f85c8351c86a04eeabb8",
)
OPTIONS = ("26b", "27a")


def cache(path, raw):
    if path.exists():
        require(
            path.is_file() and not path.is_symlink() and path.read_bytes() == raw,
            "scratch mismatch",
        )
    else:
        with path.open("xb") as dest:
            dest.write(raw)


def read_gh(path):
    job = subprocess.run(
        ["gh", "api", f"repos/{REPO}/actions/{path}"],
        check=False,
        capture_output=True,
        timeout=360,
    )
    if job.returncode:
        # Keep redirects, headers and signed response URLs out of the logs.
        error = next(
            (
                n
                for n in ("403", "404", "401", "410", "502", "503")
                if n.encode() in job.stderr
            ),
            "unavailable",
        )
        raise ValueError(f"GitHub public artifact read failed for {path} ({error})")
    return job.stdout


def upstream(spec):
    key, name, size, sha = spec
    path = WORK / (name + ".zip")
    if not path.exists():
        obj = json.loads(read_gh(f"artifacts/{key}"))
        require(
            (
                obj["workflow_run"]["id"],
                obj["workflow_run"]["head_sha"],
                obj["id"],
                obj["name"],
                obj["size_in_bytes"],
                obj["digest"],
                obj["expired"],
            )
            == (RUN, HEAD, key, name, size, "sha256:" + sha, False),
            "unexpected run or expired input",
        )
        body = read_gh(f"artifacts/{key}/zip")
        require(len(body) == size and digest(body) == sha, "archive pin")
        cache(path, body)
    return unpack(path.read_bytes(), spec)


def unpack(raw, spec):
    _, name, n, sha = spec
    require(len(raw) == n and digest(raw) == sha, "wrong source")
    rel = "gds/TT2701.oas" if name == "foundry_submission" else "shuttle_index.json"
    with ZipFile(BytesIO(raw)) as z:
        require(z.namelist().count(rel) == 1, "missing unique input " + rel)
        f = z.getinfo(rel)
        require(0 < f.file_size <= 200000000, "payload length")
        return z.read(f)


def load(role):
    require(role in OPTIONS, "unknown layout")
    if role == "26b":
        raw = (WORK / "TT2609.oas").read_bytes()
        require(len(raw) == SZ and digest(raw) == OAS, "release bytes")
        return raw, {"repo": OLD, "revision": RELEASE, "format": "oas", "sha256": OAS}
    raw = unpack((WORK / (GEOM[1] + ".zip")).read_bytes(), GEOM)
    index = unpack((WORK / (META[1] + ".zip")).read_bytes(), META)
    require(isinstance(json.loads(index), dict), "unsupported index")
    return raw, {
        "repo": REPO,
        "revision": HEAD,
        "format": "oas",
        "run": RUN,
        "sha256": digest(raw),
        "index_sha256": digest(index),
        "archives": [list(GEOM), list(META)],
    }


def acquire(role):
    WORK.mkdir(parents=True, exist_ok=True)
    if role == "26b":
        dst = WORK / "TT2609.oas"
        if not dst.exists():
            url = f"https://raw.githubusercontent.com/{OLD}/{RELEASE}/release/v.1.0.0/gds/TT2609.oas"
            body = subprocess.check_output(
                [
                    "curl",
                    "--proto",
                    "=https",
                    "--retry",
                    "3",
                    "-fsSL",
                    "--max-time",
                    "180",
                    "--max-filesize",
                    str(SZ),
                    url,
                ],
                timeout=750,
            )
            require(digest(body) == OAS and len(body) == SZ, "different OAS")
            cache(dst, body)
    elif role == "27a":
        if not all((WORK / (s[1] + ".zip")).exists() for s in (GEOM, META)):
            meta = json.loads(read_gh(f"runs/{RUN}"))
            require(
                meta["head_sha"] == HEAD
                and meta["path"] == ".github/workflows/gds.yaml"
                and meta["head_branch"] == "main"
                and meta["run_attempt"] == 1
                and meta["conclusion"] == "success"
                and meta["repository"]["private"] is False
                and meta["head_repository"]["full_name"] == REPO,
                "wrong provenance",
            )
        upstream(META)
        upstream(GEOM)
    _, source = load(role)
    print("Public layout", role, digest(formatted(source)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=OPTIONS)
    args = parser.parse_args()
    try:
        acquire(args.role)
    except Exception as err:
        print(
            "::error title=Layout input::" + str(err).replace("\n", " ")[:240],
            file=sys.stderr,
        )
        raise
