"""Build or check an offline release from published Git objects. Never pushes files.

The ZIP contains main at a single immutable revision. The self-contained bundle
also carries each pinned public data branch, including unsuccessful attempts.
Local modifications, tags, forks and other branches are never included.
"""

import argparse
import json
import os
import re
import subprocess
import tempfile
from collections import Counter
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = "https://github.com/nazeeh111/Silicon-Verdict"
PATTERN = re.compile(r"refs/heads/codex/(evidence|kit)-([1-9][0-9]{6,})")
MAIN = "refs/heads/main"
INDEX = "public-history.json"


def require(v, why):
    if not v:
        raise ValueError(why)


def git(*args, cwd=ROOT):
    # ZIP directory entries contain wall-clock DOS timestamps in addition to
    # the Unix timestamp. Use the same zone as the Linux release builder.
    env = {**os.environ, "TZ": "UTC"} if args and args[0] == "archive" else None
    return subprocess.check_output(
        ["git", "--no-replace-objects", *args], cwd=cwd, env=env
    )


def digest(path):
    with path.open("rb") as stream:
        h = sha256()
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def refs(raw):
    out = {}
    for line in raw.decode("utf-8").splitlines():
        # ls-remote uses tabs. show-ref uses a space. Neither permits
        # whitespace in a refname. Reject malformed records before filtering.
        cols = line.split()
        require(len(cols) == 2, "malformed public reference")
        commit, name = cols
        if name != MAIN and not PATTERN.fullmatch(name):
            continue
        require(
            name not in out and re.fullmatch("[0-9a-f]{40}", commit),
            "ambiguous public object",
        )
        out[name] = commit
    require(MAIN in out and len(out) > 1, "incomplete public publication")
    return out


@contextmanager
def objects(repository):
    p = subprocess.Popen(
        ["git", "--no-replace-objects", "cat-file", "--batch"],
        cwd=repository,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )

    def read(key):
        require(re.fullmatch(r"[0-9a-f]{40}", key), "bad object")
        p.stdin.write(key.encode("ascii") + b"\n")
        p.stdin.flush()
        head = p.stdout.readline().split()
        require(len(head) == 3 and head[0].decode() == key, "missing object " + key)
        length = int(head[2])
        require(0 <= length <= 128 * 1024 * 1024, "object outside review size")
        raw = p.stdout.read(length)
        require(len(raw) == length and p.stdout.read(1) == b"\n", "incomplete object")
        return head[1].decode("ascii"), raw

    try:
        yield read
    finally:
        p.stdin.close()
        p.stdout.close()
        p.wait()
    require(p.returncode == 0, "Git read failed")


def entries(read, key, prefix=""):
    kind, data = read(key)
    require(kind == "tree", "non-tree")
    pos = 0
    while pos < len(data):
        stop = data.index(b"\0", pos)
        name = data[pos:stop].decode("utf-8")
        mode, base = name.split(" ", 1)
        oid = data[stop + 1 : stop + 21].hex()
        pos = stop + 21
        require(
            base not in ("", ".", "..")
            and "/" not in base
            and "\\" not in base
            and "\n" not in base
            and not base.startswith(".env"),
            "bad evidence path",
        )
        path = prefix + base
        if mode == "40000":
            yield from entries(read, oid, path + "/")
        else:
            require(mode in ("100644", "100755"), "non-regular evidence file")
            yield path, oid


def validate_manifest(doc, run, history, files):
    require(doc["html_url"] == PUBLIC + "/actions/runs/" + run, "run identity")
    require(doc["head_sha"] in history, "evidence unrelated to the release history")
    require(doc["conclusion"] in ("success", "failure"), "incomplete run")
    require(
        re.fullmatch(r"\.github/workflows/[a-zA-Z_0-9-]+\.ya?ml", doc["path"]),
        "unexpected workflow",
    )
    require(
        bool(doc["files"]) and doc["files"] == files,
        "unlisted, missing or changed evidence",
    )
    return {
        "run": run,
        "source": doc["head_sha"],
        "conclusion": doc["conclusion"],
        "workflow": doc["path"],
        "files": len(files),
    }


def audit(repository, published):
    main = published[MAIN]
    history = set(git("rev-list", main, cwd=repository).decode().splitlines())
    inventory = {}
    with objects(repository) as read:
        for ref, key in sorted(published.items()):
            if ref == MAIN:
                continue
            match = PATTERN.fullmatch(ref)
            require(match is not None, "unapproved reference")
            kind, raw = read(key)
            header = raw.split(b"\n\n", 1)[0].splitlines()
            require(
                kind == "commit"
                and header[0].startswith(b"tree ")
                and not any(s.startswith(b"parent ") for s in header),
                "unexpected evidence ancestry",
            )
            files = {}
            manifest = None
            for name, obj in entries(read, header[0][5:].decode("ascii")):
                mode, data = read(obj)
                require(mode == "blob", "non-blob")
                if name == "manifest.json":
                    require(manifest is None, "multiple manifests")
                    manifest = data
                elif name != "README.md":
                    require(name not in files, "duplicate path")
                    files[name] = sha256(data).hexdigest()
            require(manifest is not None, "absent provenance")
            row = validate_manifest(json.loads(manifest), match[2], history, files)
            inventory[ref] = {
                "commit": key,
                "manifest_sha256": sha256(manifest).hexdigest(),
                **row,
            }
    return {
        "schema": "sv-public-history-v1",
        "repository": PUBLIC,
        "revision": main,
        "device_evidence": False,
        "fabrication_approval": False,
        "branches_by_conclusion": dict(
            Counter(r["conclusion"] for r in inventory.values())
        ),
        "files_checked": sum(d["files"] for d in inventory.values()),
        "branches": inventory,
    }


def select(index):
    require(
        index["repository"] == PUBLIC and index["schema"] == "sv-public-history-v1",
        "wrong repository",
    )
    raw = (
        index["revision"]
        + "\t"
        + MAIN
        + "\n"
        + "".join(
            r["commit"] + "\t" + name + "\n" for name, r in index["branches"].items()
        )
    ).encode()
    records = refs(raw)
    require(len(records) == len(index["branches"]) + 1, "extra reference")
    return records


def check(index_file, repo):
    locked = json.loads(index_file.read_bytes())
    names = select(locked)
    require(
        git("rev-parse", "HEAD", cwd=repo).decode().strip() == names[MAIN],
        "checkout revision",
    )
    require(audit(repo, names) == locked, "history does not match the lock")
    print(
        "PASS",
        len(locked["branches"]),
        "data branches,",
        locked["files_checked"],
        "files,",
        locked["branches_by_conclusion"],
        "revision",
        names[MAIN],
    )


def snapshots(names, limit):
    """Partition public refs while keeping the original object IDs authoritative."""
    require(type(limit) is int and 1 <= limit <= 1000, "invalid batch size")
    require(
        names == refs("".join(f"{v} {k}\n" for k, v in names.items()).encode()), "scope"
    )
    order = [MAIN, *sorted(set(names) - {MAIN})]
    return [order[i : i + limit] for i in range(0, len(order), limit)]


@contextmanager
def object_cache(source):
    """Borrow objects in this process only. Never copy or enumerate local refs."""
    if source is None:
        yield
        return
    key = "GIT_ALTERNATE_OBJECT_DIRECTORIES"
    require(not os.environ.get(key), "unexpected inherited Git cache")
    path = (
        git("rev-parse", "--path-format=absolute", "--git-path", "objects", cwd=source)
        .decode()
        .rstrip("\n")
    )
    require(
        Path(path).is_absolute()
        and Path(path).is_dir()
        and not any(c in path for c in (os.pathsep, "\n", '"')),
        "invalid object directory",
    )
    os.environ[key] = path
    try:
        yield
    finally:
        del os.environ[key]


def seed_public(repo, names):
    """Use only exact public commit objects whose reachable graph is present."""
    snapshots(names, 1)
    command = ["git", "--no-replace-objects"]
    keys = list(dict.fromkeys(names.values()))
    response = (
        subprocess.check_output(
            [*command, "cat-file", "--batch-check=%(objectname) %(objecttype)"],
            input="".join(k + "\n" for k in keys).encode(),
            cwd=repo,
        )
        .decode()
        .splitlines()
    )
    valid = set()
    for key, row in zip(keys, response, strict=True):
        require(row in (key + " commit", key + " missing"), "unexpected public object")
        if row.endswith(" commit"):
            valid.add(key)
    if not valid:
        return set()

    # A cache may have a commit and still lack one of its trees or blobs.
    # Isolate incomplete subgraphs so a single interrupted transfer cannot
    # force a download of unrelated, already verified revisions.
    def reachable(revisions):
        result = subprocess.run(
            [
                *command,
                "rev-list",
                "--objects",
                "--no-object-names",
                "--missing=error",
                "--stdin",
            ],
            cwd=repo,
            input="".join(k + "\n" for k in revisions).encode(),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            check=False,
        )
        if result.returncode == 0:
            return set(revisions)
        if len(revisions) == 1:
            print("Fetch incomplete public revision", revisions[0], flush=True)
            return set()
        middle = len(revisions) // 2
        return reachable(revisions[:middle]) | reachable(revisions[middle:])

    valid = reachable(sorted(valid))
    if not valid:
        return set()
    present = {k for k, v in names.items() if v in valid}
    changes = "".join(f"create {k} {names[k]}\n" for k in sorted(present))
    subprocess.run(
        [*command, "update-ref", "--stdin"],
        cwd=repo,
        input=changes.encode(),
        check=True,
    )
    return present


def fetch_snapshot(
    repo, names, batch_size, present=frozenset(), *, refetch_missing=False
):
    """Keep the issued identity through partial transfers and retries."""
    groups = snapshots(names, batch_size)
    require(set(present) <= set(names), "unknown cached reference")

    def fetch(group, retry=True):
        if not group:
            return
        try:
            git(
                "fetch",
                "--atomic",
                # Force a full response for missing revisions only. Normal
                # negotiation can mistake a borrowed incomplete tip for a
                # fully present object graph.
                *(["--refetch"] if refetch_missing else []),
                "--quiet",
                "--no-tags",
                "--no-write-fetch-head",
                "--no-auto-maintenance",
                PUBLIC + ".git",
                *(names[ref] + ":" + ref for ref in group),
                cwd=repo,
            )
        except subprocess.CalledProcessError:
            if len(group) > 1:
                cut = len(group) // 2
                fetch(group[:cut])
                fetch(group[cut:])
            elif retry:
                fetch(group, False)
            else:
                raise

    for i, group in enumerate(groups, 1):
        fetch([key for key in group if key not in present])
        print("Resolved public batch", i, "of", len(groups), flush=True)


def release(destination, batch_size=24, use_object_cache=False):
    with object_cache(ROOT if use_object_cache else None):
        publish_snapshot(destination, batch_size, use_object_cache)


def publish_snapshot(destination, batch_size, use_object_cache):
    # Fetch only the public service into a new bare repository. No local refs
    # or working files can change which objects make it into the release.
    require(1 <= batch_size <= 1000, "invalid batch size")
    destination = destination.resolve()
    require(not destination.exists(), "use a new destination")
    names = refs(git("ls-remote", "--heads", PUBLIC + ".git"))
    require(
        git("rev-parse", "HEAD").decode().strip() == names[MAIN],
        "checkout must match published main",
    )
    destination.mkdir(parents=True)
    repo = Path(tempfile.mkdtemp(dir=destination, prefix=".public-"))
    git("init", "--quiet", "--bare", "--initial-branch=main", cwd=repo)
    git("config", "fetch.unpackLimit", "1", cwd=repo)
    cached = seed_public(repo, names) if use_object_cache else set()
    print("Reused", len(cached), "of", len(names), "public heads", flush=True)
    fetch_snapshot(repo, names, batch_size, cached, refetch_missing=use_object_cache)
    actual = refs(git("show-ref", "--heads", cwd=repo))
    require(actual == names, "public heads moved during fetch. Start a new snapshot")
    lock = destination / INDEX
    lock.write_text(json.dumps(audit(repo, names), sort_keys=True, indent=2) + "\n")
    archive = destination / "Silicon-Verdict.zip"
    bundle = destination / "Silicon-Verdict.bundle"
    git(
        "archive",
        "--format=zip",
        "--prefix=Silicon-Verdict/",
        "--output=" + str(archive),
        names[MAIN],
        cwd=repo,
    )
    git("bundle", "create", str(bundle), "--branches", "HEAD", cwd=repo)
    listed = git("bundle", "list-heads", str(bundle), cwd=repo).decode().splitlines()
    require(
        set(listed)
        == {value + " " + name for name, value in names.items()}
        | {names[MAIN] + " HEAD"},
        "bundle membership",
    )
    git("bundle", "verify", str(bundle), cwd=repo)
    (destination / "SHA256SUMS").write_text(
        "".join(digest(f) + "  " + f.name + "\n" for f in (archive, bundle, lock))
    )
    check(lock, repo)
    print("Ready for offline review", destination)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--build",
        type=Path,
        metavar="NEW_DIRECTORY",
        help="fetch an immutable snapshot from public GitHub",
    )
    mode.add_argument(
        "--check",
        type=Path,
        metavar="PUBLIC_HISTORY_JSON",
        help="audit local Git objects offline",
    )
    p.add_argument(
        "--batch-size",
        type=int,
        default=24,
        help="number of hosted refs to fetch at a time during --build (1 to 1000)",
    )
    p.add_argument(
        "--use-object-cache",
        action="store_true",
        help="borrow exact published objects from this checkout while building",
    )
    opts = p.parse_args()
    if opts.use_object_cache and not opts.build:
        p.error("--use-object-cache requires --build")
    if opts.build:
        release(opts.build, opts.batch_size, opts.use_object_cache)
    else:
        check(opts.check, ROOT)
