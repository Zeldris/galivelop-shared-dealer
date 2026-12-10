"""Test of the consumer: the copies of gart (or of foreign schemas) are as `gart vendor` made them (gart-H11, invariant 11).

Written by `gart vendor --test <path> --copy <folder>...`, which fills `COPIES`. Do not edit the copies: update them with
`gart vendor <dest> --update`. It uses only `hashlib`, `json`, `os`, `stat` and `unittest` and never imports the copy, so
it does not trust the code it checks. It does what `gart.vendor.vendor_check` does: sha256 of the bytes of each file of
`VENDOR.json`, and no file besides them (`__pycache__`, `*.pyc` and `VENDOR.json` are ignored). A file of the table that
is not a regular file (a symlink, a FIFO, a device) is modified and is never opened.
"""

import hashlib
import json
import os
import stat
import unittest

# Folders of the copies, relative to this file. Filled by `gart vendor --test`.
COPIES = ["../gart"]

MANIFEST = "VENDOR.json"
HERE = os.path.dirname(os.path.abspath(__file__))


def _skipped(name):
    return name == "__pycache__" or name.endswith(".pyc")


def _walk(root):
    """POSIX paths, relative to `root`, of the files below it (a symlink to a folder is listed, not followed)."""
    found = []
    for base, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not _skipped(d))
        rel = os.path.relpath(base, root)
        prefix = "" if rel == "." else rel.replace(os.sep, "/") + "/"
        for name in names:
            if not _skipped(name):
                found.append(prefix + name)
        for d in dirs:
            if os.path.islink(os.path.join(base, d)):
                found.append(prefix + d)
    return sorted(found)


def _hash(path):
    """`sha256:<hex>` of the bytes of `path`, or None if it is not a regular file (it is then not opened)."""
    if not stat.S_ISREG(os.lstat(path).st_mode):
        return None
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return "sha256:" + digest.hexdigest()


def problems(folder):
    """The lines that say what differs in the copy `folder` from its `VENDOR.json`; empty if it is as copied."""
    try:
        with open(os.path.join(folder, MANIFEST), encoding="utf-8") as handle:
            table = json.load(handle)["files"]
        if not isinstance(table, dict):
            raise TypeError("files is not an object")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return ["%s: cannot be read as a VENDOR.json (%s)" % (MANIFEST, exc.__class__.__name__)]
    try:
        on_disk = set(_walk(folder)) - {MANIFEST}
    except OSError:
        on_disk = set()
    found = []
    for rel in sorted(set(table) | on_disk):
        if rel not in on_disk:
            found.append("%s: missing (it is in %s)" % (rel, MANIFEST))
        elif rel not in table:
            found.append("%s: extra (it is not in %s)" % (rel, MANIFEST))
        else:
            try:
                digest = _hash(os.path.join(folder, rel))
                same = digest is not None and digest == table[rel]
            except OSError:
                same = False
            if not same:
                found.append("%s: modified since %s" % (rel, MANIFEST))
    return found


class VendorCopiesTest(unittest.TestCase):
    def test_there_are_copies_to_check(self):
        self.assertTrue(COPIES, "COPIES is empty: write this test with `gart vendor --test`")

    def test_every_copy_is_as_vendored(self):
        for copy in COPIES:
            folder = os.path.normpath(os.path.join(HERE, *copy.split("/")))
            with self.subTest(copy=copy):
                found = problems(folder)
                self.assertEqual(found, [], "\n" + "\n".join("%s/%s" % (copy, line) for line in found))


if __name__ == "__main__":
    unittest.main()
