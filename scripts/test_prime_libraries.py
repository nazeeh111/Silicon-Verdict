"""A transient interruption may be retried. Different library bytes must fail."""

from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import call, patch
from urllib.error import HTTPError, URLError

from characterization import library
from scripts import prime_libraries as retry


def status(code, delay=None):
    headers = {"Retry-After": delay} if delay is not None else {}
    return HTTPError("https://example.invalid/", code, "test", headers, None)


class Fetch(TestCase):
    def test_resume_from_hash_checked_bytes(self):
        a, b = b"source A", b"source B"
        spec = {
            "repository": "owner/design",
            "commit": "1" * 40,
            "path": "inputs",
            "files": {"a": sha256(a).hexdigest(), "b": sha256(b).hexdigest()},
        }
        with TemporaryDirectory(ignore_cleanup_errors=True) as d:
            folder = Path(d)
            with (
                patch.object(
                    library,
                    "verify",
                    side_effect=lambda fetch: library.check_files(spec, fetch, folder),
                ),
                patch.object(
                    library,
                    "urlopen",
                    side_effect=[BytesIO(a), status(503, "4"), BytesIO(b)],
                ) as get,
                patch.object(retry, "sleep") as pause,
            ):
                retry.prime()
                self.assertEqual(
                    [x.args[0].split("/")[-1] for x in get.call_args_list],
                    ["a", "b", "b"],
                )
                self.assertEqual(
                    [p.read_bytes() for p in (folder / "a", folder / "b")], [a, b]
                )
                pause.assert_called_once_with(4)
                (folder / "a").write_bytes(b"different bytes")
                with self.assertRaisesRegex(ValueError, "missing or changed"):
                    retry.prime()
                self.assertEqual(get.call_count, 3)
                pause.assert_called_once_with(4)

    def test_bound_the_retry_budget(self):
        with (
            patch.object(
                library,
                "verify",
                side_effect=[
                    URLError(TimeoutError()),
                    ConnectionResetError(),
                    status(503),
                    status(502),
                ],
            ) as check,
            patch.object(retry, "sleep") as pause,
        ):
            with self.assertRaises(HTTPError):
                retry.prime()
            self.assertEqual(check.call_count, 4)
            self.assertEqual(pause.call_args_list, [call(2), call(5), call(12)])

    def test_do_not_hide_bad_inputs_or_persistent_errors(self):
        for cause in (
            status(404),
            status(403),
            status(429, "61"),
            status(503, "invalid"),
            URLError("certificate mismatch"),
            ValueError("download digest mismatch"),
            FileExistsError("cache"),
            PermissionError("folder"),
        ):
            with (
                self.subTest(error=type(cause).__name__),
                patch.object(library, "verify", side_effect=cause) as check,
                patch.object(retry, "sleep") as pause,
            ):
                with self.assertRaises(type(cause)):
                    retry.prime()
                check.assert_called_once_with(fetch=True)
                pause.assert_not_called()
