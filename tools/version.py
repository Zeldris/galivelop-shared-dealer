#!/usr/bin/env python3
"""Check that gvsd, the app and the release tag share one version (stdlib only, Python >= 3.10).

PEP 440 `0.1.0a2` <-> semver `0.1.0-alpha.2` <-> tag `v0.1.0-a2` (also b/beta and rc).
Usage: version.py [--root DIR] [--tag TAG] [--prerelease]
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

KINDS = {"a": "alpha", "b": "beta", "rc": "rc"}
PEP = re.compile(r"^(\d+\.\d+\.\d+)(?:(a|b|rc)(\d+))?$")
SEMVER = re.compile(r"^(\d+\.\d+\.\d+)(?:-(alpha|beta|rc)\.(\d+))?$")
TAG = re.compile(r"^v(\d+\.\d+\.\d+)(?:-(a|b|rc)(\d+))?$")


def _parts(text: str, pattern: re.Pattern, what: str) -> tuple[str, str, str]:
    found = pattern.match(text)
    if not found:
        raise ValueError(f"unrecognised {what} version {text!r}")
    return found.group(1), found.group(2) or "", found.group(3) or ""


def canonical(text: str, form: str) -> tuple[str, str, str]:
    """(X.Y.Z, kind a|b|rc or '', N or '') of a version written as `pep`, `semver` or `tag`."""
    base, kind, number = _parts(text, {"pep": PEP, "semver": SEMVER, "tag": TAG}[form], form)
    if form == "semver" and kind:
        kind = {v: k for k, v in KINDS.items()}[kind]
    return base, kind, number


def to_semver(pep: str) -> str:
    base, kind, number = canonical(pep, "pep")
    return f"{base}-{KINDS[kind]}.{number}" if kind else base


def to_tag(pep: str) -> str:
    base, kind, number = canonical(pep, "pep")
    return f"v{base}-{kind}{number}" if kind else f"v{base}"


def read_gvsd(root: Path) -> str:
    found = re.search(r'^__version__\s*=\s*"([^"]*)"', (root / "gvsd" / "__init__.py").read_text("utf-8"), re.M)
    if not found:
        raise ValueError("no __version__ in gvsd/__init__.py")
    return found.group(1)


def read_cargo(root: Path) -> str:
    text = (root / "app" / "Cargo.toml").read_text("utf-8")
    section = re.search(r"^\[workspace\.package\]\s*$(.*?)(?=^\[|\Z)", text, re.M | re.S)
    found = section and re.search(r'^version\s*=\s*"([^"]*)"', section.group(1), re.M)
    if not found:
        raise ValueError("no [workspace.package] version in app/Cargo.toml")
    return found.group(1)


PACKAGER = Path("app") / "crates" / "gvsd-app" / "Cargo.toml"


def read_packager(root: Path) -> str | None:
    """`version` of [package.metadata.packager] in gvsd-app's Cargo.toml (cargo-packager), None if absent."""
    path = root / PACKAGER
    if not path.is_file():
        return None
    section = re.search(r"^\[package\.metadata\.packager\]\s*$(.*?)(?=^\[|\Z)", path.read_text("utf-8"), re.M | re.S)
    found = section and re.search(r'^version\s*=\s*"([^"]*)"', section.group(1), re.M)
    if not found:
        raise ValueError(f"no [package.metadata.packager] version in {PACKAGER.as_posix()}")
    return found.group(1)


def check(root: Path, tag: str | None = None) -> str:
    """The shared PEP 440 version, or ValueError saying what does not match."""
    gvsd, cargo, packager = read_gvsd(root), read_cargo(root), read_packager(root)
    canonical(gvsd, "pep")
    canonical(cargo, "semver")
    if to_semver(gvsd) != cargo:
        raise ValueError(f"version mismatch: gvsd {gvsd!r} (= {to_semver(gvsd)}) vs app/Cargo.toml {cargo!r}")
    if packager is not None and packager != cargo:
        raise ValueError(f"version mismatch: {PACKAGER.as_posix()} packager {packager!r} vs app/Cargo.toml {cargo!r}")
    if tag is not None:
        canonical(tag, "tag")
        if tag != to_tag(gvsd):
            raise ValueError(f"tag {tag!r} does not match gvsd {gvsd!r} (expected {to_tag(gvsd)})")
    return gvsd


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--tag")
    parser.add_argument("--prerelease", action="store_true", help="print true/false instead of the version")
    options = parser.parse_args(argv)
    try:
        version = check(options.root, options.tag)
    except (ValueError, OSError) as exc:
        print(f"version: {exc}", file=sys.stderr)
        return 1
    print(str(bool(canonical(version, "pep")[1])).lower() if options.prerelease else version)
    return 0


if __name__ == "__main__":
    sys.exit(main())
