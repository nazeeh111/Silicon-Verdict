"""Prepare and authenticate the downloadable files without operating hardware.

Assembly and inspection work locally. The optional upload command only adds
checked files to an exact-revision GitHub draft with no conflicting assets. No tag creation,
publication, replacement or manufacturing submission is implemented here.
"""

import argparse
import http.client
import json
import os
import re
import subprocess
import sys
import time
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import distribute
import parts
import portable
from portable import digest, git, require

REPO = "nazeeh111/Silicon-Verdict"
DOWNLOADS = "DOWNLOADS.sha256"
CHECK = "SHA256SUMS"
INDEX = "release.json"
TAG = r"v[0-9]+[.][0-9]+[.][0-9]+-rc[.][0-9]+"


def inputs():
    rev = git("rev-parse", "HEAD").decode().strip()
    require(
        re.fullmatch("[a-f0-9]{40}", rev)
        and not git("status", "--porcelain", "--untracked-files=no"),
        "use a clean source checkout",
    )
    require(
        Path(__file__).read_bytes()
        == git("show", rev + ":scripts/research_release.py"),
        "uncommitted release driver",
    )
    return rev


def link(src, dst):
    require(src.is_file() and not src.is_symlink(), "ordinary file required")
    os.link(src, dst)


def snapshot(out):
    revision = inputs()
    out.parent.mkdir(parents=True, exist_ok=True)
    require(not out.exists(), "new directory required")
    with TemporaryDirectory(dir=out.parent) as scratch:
        data = Path(scratch) / "snapshot"
        portable.release(data, batch_size=12, use_object_cache=True)
        meta = json.loads((data / portable.INDEX).read_bytes())
        require(meta["revision"] == revision, "unexpected public tip")
        out.mkdir()
        for name in (*distribute.PORTABLE, CHECK):
            link(data / name, out / name)
    print(
        "SNAPSHOT", revision, len(meta["branches"]), meta["files_checked"], flush=True
    )
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(
            "::notice title=Verified public snapshot::"
            + json.dumps(
                {
                    "commit": revision,
                    "branches": len(meta["branches"]),
                    "conclusions": meta["branches_by_conclusion"],
                    "files": meta["files_checked"],
                    "index_sha256": digest(out / portable.INDEX),
                },
                sort_keys=True,
                separators=(",", ":"),
            ),
            flush=True,
        )


def assemble(public, out):
    rev = inputs()
    public = public.resolve()
    out = out.resolve()
    require(not out.exists(), "new output required")
    distribute.files(public, distribute.PORTABLE)
    require(
        json.loads((public / portable.INDEX).read_bytes())["revision"] == rev,
        "revision moved",
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as scratch:
        fresh = Path(scratch) / "clean"
        # A bundle clone has no dependency on the generator's object database.
        git(
            "clone",
            "--no-tags",
            "--branch",
            "main",
            str(public / parts.BUNDLE),
            str(fresh),
        )
        require(
            not (fresh / ".git/objects/info/alternates").exists(),
            "borrowed Git objects",
        )
        require(
            git("rev-parse", "HEAD", cwd=fresh).decode().strip() == rev,
            "wrong checkout",
        )
        git("fsck", "--connectivity-only", "--no-dangling", cwd=fresh)

        def run(*args):
            subprocess.run([sys.executable, "-B", "-u", *args], cwd=fresh, check=True)

        run("scripts/portable.py", "--check", str(public / portable.INDEX))
        run("scripts/replay.py")
        run(
            "scripts/distribute.py",
            "--out",
            str(out),
            "--portable",
            str(public),
            "--link-bundle",
        )
        require(not git("status", "--porcelain", cwd=fresh), "dirty reproduction")
        print("REPRODUCED_BUNDLE", rev, flush=True)


def receipt(entries):
    return "".join(
        f"{h}  {name}\n" for name, (size, h) in sorted(entries.items())
    ).encode("ascii")


def inventory(root):
    require(
        root.is_dir() and not root.is_symlink(), "ordinary download directory required"
    )
    files = {}
    for path in root.iterdir():
        require(
            re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", path.name)
            and path.is_file()
            and not path.is_symlink()
            and 0 < path.stat().st_size < parts.LIMIT,
            "unexpected or oversized asset",
        )
        files[path.name] = (path.stat().st_size, digest(path))
    require(
        0 < len(files) <= 1000 and len({k.casefold() for k in files}) == len(files),
        "ambiguous asset inventory",
    )
    return files


def validate(folder, rev):
    files = inventory(folder)
    wanted = (folder / DOWNLOADS).read_bytes()
    require(
        wanted == receipt({k: v for k, v in files.items() if k != DOWNLOADS}),
        "download manifest mismatch",
    )
    meta = json.loads((folder / INDEX).read_bytes())
    history = json.loads((folder / portable.INDEX).read_bytes())
    require(
        meta["commit"] == history["revision"] == rev
        and meta["schema"] == "sv-research-release-v1"
        and meta["full_git_snapshot"] is True
        and meta["approved_for_submission"] is False
        and type(meta["hardware_measurements"]) is int
        and meta["hardware_measurements"] == 0,
        "wrong source or hardware status",
    )
    kits = {"silicon-verdict-" + key + ".zip" for key in distribute.TESTS}
    payloads = kits | set(distribute.EXPORTS) | set(distribute.PORTABLE)
    require(
        set(meta["review_kits"]) == kits
        and set(meta["files"]) == payloads
        and all(
            k["approved_for_submission"] is False for k in meta["review_kits"].values()
        ),
        "different release scope",
    )
    joined = distribute.receipts(folder)
    require(
        set(joined) == payloads | {INDEX} and joined[INDEX] == files[INDEX][1],
        "source inventory",
    )
    segments = json.loads((folder / parts.INDEX).read_bytes())
    count = len(segments["parts"])
    require(
        0 < count <= 1000
        and set(files)
        == (payloads - {parts.BUNDLE})
        | {INDEX, CHECK, DOWNLOADS, parts.INDEX}
        | {parts.part(i + 1) for i in range(count)},
        "transport inventory",
    )
    parts.read(folder)
    for k, item in meta["files"].items():
        pair = (
            (segments["bytes"], segments["sha256"]) if k == parts.BUNDLE else files[k]
        )
        require(
            (item["bytes"], item["sha256"]) == pair and pair[1] == joined[k],
            "asset differs " + k,
        )
    return files


def stage(distribution, out):
    rev = inputs()
    meta = distribute.checked(distribution)
    require(
        meta["full_git_snapshot"] and meta["commit"] == rev,
        "complete public snapshot required",
    )
    parts.split(distribution, out)
    for key in [INDEX, CHECK, *meta["files"]]:
        if key != parts.BUNDLE:
            link(distribution / key, out / key)
    rows = receipt(inventory(out))
    with (out / DOWNLOADS).open("xb") as writer:
        writer.write(rows)
    publish_manifest(rev, validate(out, rev))


def witness(revision, entries):
    """Bind every filename, byte length and digest to one checked build."""
    require(re.fullmatch("[a-f0-9]{40}", revision), "invalid commit")
    expected = receipt({k: v for k, v in entries.items() if k != DOWNLOADS})
    require(
        entries.get(DOWNLOADS) == (len(expected), sha256(expected).hexdigest()),
        "different hosted download receipt",
    )
    encoding = json.dumps(entries, sort_keys=True, separators=(",", ":")).encode(
        "ascii"
    )
    return {
        "schema": "sv-hosted-review-1",
        "commit": revision,
        "files": len(entries),
        "bytes": sum(size for size, _ in entries.values()),
        "inventory_sha256": sha256(encoding).hexdigest(),
        "downloads_sha256": entries[DOWNLOADS][1],
    }


def hosted(record, pin, revision, number, tag, draft):
    """Read only. The caller must obtain the witness independently of the release."""
    require(
        type(number) is int
        and number > 0
        and record["id"] == number
        and record["draft"] is draft
        and type(draft) is bool
        and record["prerelease"] is True
        and record["target_commitish"] == revision
        and record["tag_name"] == tag
        and re.fullmatch(TAG, tag),
        "different hosted prerelease",
    )
    files = uploaded_files(record["assets"])
    require(
        type(pin.get("files")) is int
        and type(pin.get("bytes")) is int
        and pin == witness(revision, files),
        "different hosted inventory",
    )
    return pin


def publish_manifest(revision, entries):
    pin = json.dumps(witness(revision, entries), sort_keys=True, separators=(",", ":"))
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print("::notice title=Verified download inventory::" + pin, flush=True)
    else:
        print("INVENTORY", pin, flush=True)
    print("SOURCE_COMMIT", revision, flush=True)
    for name, (size, s) in sorted(entries.items()):
        print("ASSET", s, size, name, flush=True)
    print(
        "TRANSPORT",
        len(entries),
        sum(item[0] for item in entries.values()),
        entries[DOWNLOADS][1],
        flush=True,
    )


def remote(record, revision, number):
    require(
        type(number) is int
        and number > 0
        and record["id"] == number
        and record["draft"] is True
        and record["prerelease"] is True
        and record["target_commitish"] == revision
        and re.fullmatch(TAG, record["tag_name"]),
        "use a matching prerelease draft",
    )
    return record["tag_name"]


def uploaded_files(uploaded):
    require(type(uploaded) is list and len(uploaded) <= 1000, "hosted asset list")
    actual = {}
    for row in uploaded:
        key = row["name"]
        require(
            row["state"] == "uploaded"
            and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", key)
            and type(row["size"]) is int
            and 0 < row["size"] < parts.LIMIT
            and key not in actual
            and re.fullmatch("sha256:[a-f0-9]{64}", row.get("digest") or ""),
            "unverified or duplicate remote file",
        )
        actual[key] = (row["size"], row["digest"].split(":")[1])
    return actual


def compare(uploaded, expected):
    require(uploaded_files(uploaded) == expected, "hosted bytes differ")


def staged(rows, expected):
    """Allow an interrupted transfer only when every staged byte matches."""
    names = {row["name"] for row in rows}
    require(names <= expected.keys(), "foreign asset on release")
    compare(rows, {key: expected[key] for key in names})
    return names


def upload(number, path, size):
    """Stream a file to this release ID over HTTPS, with known length.

    No credential, redirect location or server response body is logged.
    No redirects, deletions or replacement uploads are followed.
    """
    require(type(number) is int and number > 0, "numeric release ID required")
    require(
        re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", path.name)
        and path.is_file()
        and not path.is_symlink()
        and path.stat().st_size == size
        and 0 < size < parts.LIMIT,
        "changed upload source",
    )
    token = os.environ.get("GH_TOKEN")
    require(token, "release job token required")
    media = {
        ".pdf": "application/pdf",
        ".json": "application/json",
        ".zip": "application/zip",
        ".gz": "application/gzip",
        ".sha256": "text/plain",
    }.get(path.suffix, "application/octet-stream")
    server = http.client.HTTPSConnection(
        "uploads.github.com", timeout=600, blocksize=1024 * 1024
    )
    try:
        with path.open("rb") as stream:
            server.request(
                "POST",
                f"/repos/{REPO}/releases/{number}/assets?name={path.name}",
                body=stream,
                headers={
                    "Content-Type": media,
                    "Content-Length": str(size),
                    "Accept": "application/vnd.github+json",
                    "Authorization": "Bearer " + token,
                    "User-Agent": "Silicon-Verdict-release",
                },
            )
        response = server.getresponse()
        if response.status in (408, 429, 500, 502, 503, 504):
            raise ConnectionError(f"temporary upload failure {response.status}")
        require(
            response.status == 201, f"asset upload failed with HTTP {response.status}"
        )
        return json.loads(response.read(1024 * 1024))
    finally:
        server.close()


def transfer(folder, entries, get, number, revision):
    """Recheck identity, draft flags, names, digests and sizes before every write."""
    draft = get()
    tag = remote(draft, revision, number)
    present = staged(draft["assets"], entries)

    def confirm(before):
        current = get()
        require(remote(current, revision, number) == tag, "draft changed")
        seen = staged(current["assets"], entries)
        require(before <= seen, "draft lost an asset")
        return seen

    # Post the transport receipt last. Never imply a partial upload is complete.
    for name in sorted(entries, key=lambda k: (k == DOWNLOADS, k)):
        wanted = entries[name]
        path = folder / name
        require(
            path.is_file()
            and not path.is_symlink()
            and path.stat().st_size == wanted[0]
            and digest(path) == wanted[1],
            "different local asset " + name,
        )
        for attempt in range(3):
            present = confirm(present)
            if name in present:
                break
            try:
                response = upload(number, path, wanted[0])
            except (OSError, http.client.HTTPException):
                # A failed client read can follow a successful server write.
                # Check the original draft again before any retry.
                time.sleep(3 * (attempt + 1))
                present = confirm(present)
                if name in present:
                    break
                if attempt == 2:
                    raise
                continue
            compare([response], {name: wanted})
            present.add(name)
            break
        require(name in present, "unconfirmed transfer")
        print("VERIFIED_DRAFT_ASSET", name, flush=True)
    require(confirm(present) == set(entries), "missing remote file")
    print("DRAFT_CHECKED", number, tag, revision, len(entries), flush=True)


def attach(folder, number):
    rev = inputs()
    require(
        os.environ.get("GITHUB_REPOSITORY") == REPO
        and os.environ.get("GITHUB_REF") == "refs/heads/main"
        and os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
        and os.environ.get("GITHUB_SHA") == rev
        and type(number) is int
        and number > 0,
        "manual repository run required",
    )
    base = f"repos/{REPO}/releases/{number}"

    def get():
        return json.loads(subprocess.check_output(["gh", "api", base]))

    transfer(folder, validate(folder, rev), get, number, rev)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    commands.add_parser("snapshot").add_argument("out", type=Path)
    for name in ("assemble", "stage"):
        child = commands.add_parser(name)
        child.add_argument("source", type=Path)
        child.add_argument("out", type=Path)
    commands.add_parser("check").add_argument("source", type=Path)
    inspect = commands.add_parser(
        "hosted",
        help="compare GitHub release metadata with an independent workflow notice",
    )
    inspect.add_argument("record", type=Path)
    inspect.add_argument("pin", type=Path)
    inspect.add_argument("tag")
    inspect.add_argument("number", type=int)
    inspect.add_argument("--draft", action="store_true")
    delivery = commands.add_parser("attach")
    delivery.add_argument("source", type=Path)
    delivery.add_argument("number", type=int)
    args = cli.parse_args()
    if args.action == "snapshot":
        snapshot(args.out)
    elif args.action == "assemble":
        assemble(args.source, args.out)
    elif args.action == "stage":
        stage(args.source, args.out)
    elif args.action == "check":
        version = inputs()
        publish_manifest(version, validate(args.source, version))
    elif args.action == "hosted":
        checked = hosted(
            json.loads(args.record.read_bytes()),
            json.loads(args.pin.read_bytes()),
            inputs(),
            args.number,
            args.tag,
            args.draft,
        )
        print("HOSTED_METADATA", json.dumps(checked, sort_keys=True))
    else:
        attach(args.source, args.number)


if __name__ == "__main__":
    main()
