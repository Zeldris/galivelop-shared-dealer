"""`python3 -m gart`: the command line of gart (gart-H6, DDD §6).

Commands:

- `validate <file>`: the artifact against the schema of its `kind`; one line per error.
- `migrate <file> --to <kind> [--migrations module:NAME]`: the artifact migrated, as JSON.
- `list`: the kinds of the schemas folder.
- `show <kind>`: the schema of a kind, as JSON.
- `hash <file> [--bytes]`: the content hash of the JSON, or of the bytes of the file with `--bytes`.
- `ref <file>`: the `ArtifactRef` of the artifact, as JSON.
- `fingerprints [--write | --check]`: print, write or check the fingerprints of the stable kinds.
- `vendor <dest> [--update]`: copy the package to `<dest>/gart/`, with its `VENDOR.json` (gart-H11).
- `vendor <dest> --foreign DIR --source REPO --version TEXT [--update]`: copy the schemas of DIR to `<dest>/<REPO>/`.
- `vendor --check <copy>`: the files of the copy against its `VENDOR.json`; one line per file that differs.
- `vendor --test <file> [--copy FOLDER ...] [--update]`: write the consumer's test of its copies (no import of gart);
  each `--copy` is a folder of a copy relative to the test file (default `gart`).

Options valid before and after the command: `--lang es|en` (default `gart.i18n.default_lang()`), `--schemas DIR`
(default: the `schemas` folder of the package), `--owner NS` (the folder is the own folder of namespace NS: a schema of
another namespace is a `SchemaError`, invariant 12) and `--json`.

Exit codes: 0 fine; 1 invalid data or a failed check (validation errors, invalid JSON, an artifact without a valid
`kind`, a `MigrationError`, `fingerprints --check` or `vendor --check` that fails); 2 usage, a `vendor` destination or test file that exists (without `--update`), a `SchemaError` (unknown kind, invalid schema, duplicate kind,
unreadable folder or file; also in `fingerprints --check`), an empty `--schemas` or migrations that cannot be imported (even if the module calls `sys.exit()`). Results go to stdout, errors to stderr (with
`--json`, the validation errors go to stdout as a list). `main` always returns the code: the `SystemExit` of argparse
(`--help` is 0, a usage error 2) is caught and returned.
"""

from __future__ import annotations

import argparse
import importlib
import json
import sys
from pathlib import Path
from typing import Any

from gart.canon import CanonError, content_hash, file_hash, loads_strict
from gart.i18n import LANGS, default_lang, format_error, t
from gart.kind_id import KindId, KindIdError
from gart.migrate import MigrationError, Migrations, migrate
from gart.ref import artifact_ref
from gart.registry import FINGERPRINTS, Registry
from gart.schema import SchemaError
from gart.vendor import VendorError, vendor_check, vendor_foreign, vendor_package, write_vendor_test

DEFAULT_SCHEMAS = Path(__file__).parent / "schemas"


class _Exit(Exception):
    """Ends the command with this exit code (the message was already printed)."""

    def __init__(self, code: int) -> None:
        super().__init__(code)
        self.code = code


def _prescan_lang(argv: list[str]) -> str:
    """The `--lang` of `argv` if it is a known language, else `default_lang()`; read before argparse so the help speaks it."""
    for i, arg in enumerate(argv):
        if arg == "--lang" and i + 1 < len(argv):
            value = argv[i + 1]
        elif arg.startswith("--lang="):
            value = arg[len("--lang="):]
        else:
            continue
        if value in LANGS:
            return value
    return default_lang()


def _parser(lang: str) -> argparse.ArgumentParser:
    def h(key: str) -> str:
        return t(key, lang)

    # Options are in a parent parser with `SUPPRESS` defaults, so one given after the command does not
    # overwrite one given before the command (and the other way round); `main` fills in what is missing.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--lang", choices=LANGS, default=argparse.SUPPRESS, help=h("cli.help.lang"))
    common.add_argument("--schemas", metavar="DIR", default=argparse.SUPPRESS, help=h("cli.help.schemas"))
    common.add_argument("--owner", metavar="NS", default=argparse.SUPPRESS, help=h("cli.help.owner"))
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help=h("cli.help.json"))

    parser = argparse.ArgumentParser(prog="python3 -m gart", description=h("cli.description"), parents=[common])
    sub = parser.add_subparsers(dest="command", required=True, metavar=h("cli.help.commands"))

    def add(name: str) -> argparse.ArgumentParser:
        return sub.add_parser(name, parents=[common], help=h(f"cli.help.{name}"), description=h(f"cli.help.{name}"))

    p = add("validate")
    p.add_argument("file", help=h("cli.help.file"))
    p = add("migrate")
    p.add_argument("file", help=h("cli.help.file"))
    p.add_argument("--to", required=True, metavar="KIND", help=h("cli.help.to"))
    p.add_argument("--migrations", metavar="MODULE:NAME", help=h("cli.help.migrations"))
    add("list")
    p = add("show")
    p.add_argument("kind", help=h("cli.help.kind"))
    p = add("hash")
    p.add_argument("file", help=h("cli.help.file"))
    p.add_argument("--bytes", action="store_true", help=h("cli.help.bytes"))
    p = add("ref")
    p.add_argument("file", help=h("cli.help.file"))
    p = add("fingerprints")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--write", action="store_true", help=h("cli.help.fp_write"))
    group.add_argument("--check", action="store_true", help=h("cli.help.fp_check"))
    p = add("vendor")
    p.add_argument("dest", nargs="?", help=h("cli.help.vendor_dest"))
    p.add_argument("--check", metavar="COPY", help=h("cli.help.vendor_check"))
    p.add_argument("--foreign", metavar="DIR", help=h("cli.help.vendor_foreign"))
    p.add_argument("--source", metavar="REPO", help=h("cli.help.vendor_source"))
    p.add_argument("--version", metavar="TEXT", help=h("cli.help.vendor_version"))
    p.add_argument("--test", metavar="FILE", help=h("cli.help.vendor_test"))
    p.add_argument("--copy", metavar="FOLDER", action="append", help=h("cli.help.vendor_copy"))
    p.add_argument("--update", action="store_true", help=h("cli.help.vendor_update"))
    return parser


def _err(text: str) -> None:
    print(text, file=sys.stderr)


def _dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)


def _read(path: str, lang: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        _err(t("cli.read_failed", lang, path=path, error=exc))
        raise _Exit(2) from None


def _artifact(path: str, lang: str) -> Any:
    try:
        return loads_strict(_read(path, lang))
    except CanonError as exc:
        _err(format_error(exc, lang))
        raise _Exit(1) from None


def _kind(artifact: Any, lang: str) -> str:
    """The `kind` of the artifact; exit 1 if it has none or it is not a `KindId`."""
    if not isinstance(artifact, dict) or "kind" not in artifact:
        _err(t("cli.no_kind", lang))
        raise _Exit(1)
    try:
        KindId.parse(artifact["kind"])
    except KindIdError as exc:
        _err(format_error(exc, lang))
        raise _Exit(1) from None
    return artifact["kind"]


def _migrations(spec: str, lang: str) -> Migrations:
    """The `Migrations` named `module:NAME`. Imports only what the user names, never anything from the schemas folder
    (Q-36): the folder is data, not code."""
    module_name, sep, name = spec.partition(":")
    if not sep or not module_name or not name or ":" in name:
        _err(t("cli.migrations_spec", lang, spec=spec))
        raise _Exit(2)
    try:
        module = importlib.import_module(module_name)
    # The module is the user's: any failure at import (even a sys.exit()) is "cannot import".
    except (Exception, SystemExit) as exc:
        _err(t("cli.migrations_import", lang, spec=spec, error=repr(exc)))
        raise _Exit(2) from None
    try:
        value = getattr(module, name)
    except AttributeError:
        _err(t("cli.migrations_attr", lang, module=module_name, name=name))
        raise _Exit(2) from None
    if not isinstance(value, Migrations):
        _err(t("cli.migrations_type", lang, spec=spec))
        raise _Exit(2)
    return value


def _report(errors: list, ok_key: str, lang: str, as_json: bool) -> int:
    """Print validation errors (stderr, or a JSON list on stdout) or the `ok_key` text; the exit code."""
    if as_json:
        print(_dump([
            {"path": e.path, "code": e.code, "params": e.params, "message": format_error(e, lang)} for e in errors
        ]))
    elif errors:
        for e in errors:
            _err(format_error(e, lang))
    else:
        print(t(ok_key, lang))
    return 1 if errors else 0


def _validate(args: Any, registry: Registry, lang: str, as_json: bool) -> int:
    artifact = _artifact(args.file, lang)
    return _report(registry.validate(artifact, _kind(artifact, lang)), "cli.valid", lang, as_json)


def _vendor(args: Any, lang: str, as_json: bool) -> int:
    foreign = (args.foreign, args.source, args.version)
    if args.test is not None:
        if args.check is not None or args.dest is not None or any(v is not None for v in foreign):
            _err(t("cli.vendor.usage_test", lang))
            return 2
        copies = args.copy or ["gart"]
        try:
            write_vendor_test(args.test, copies, update=args.update)
        except VendorError as exc:
            _err(t(exc.code, lang, **exc.params))
            return 2
        if as_json:
            print(_dump({"path": args.test, "copies": copies}))
        else:
            print(t("cli.vendor.done_test", lang, path=args.test, copies=", ".join(copies)))
        return 0
    if args.copy is not None:
        _err(t("cli.vendor.usage_test", lang))
        return 2
    if args.check is not None:
        if args.dest is not None or args.update or any(v is not None for v in foreign):
            _err(t("cli.vendor.usage_check", lang))
            return 2
        return _report(vendor_check(args.check), "cli.vendor.ok", lang, as_json)
    if args.dest is None:
        _err(t("cli.vendor.usage_dest", lang))
        return 2
    if args.foreign is None and (args.source is not None or args.version is not None) or (
        args.foreign is not None and (args.source is None or args.version is None)
    ):
        _err(t("cli.vendor.usage_foreign", lang))
        return 2
    try:
        if args.foreign is None:
            manifest = vendor_package(args.dest, update=args.update)
        else:
            manifest = vendor_foreign(args.dest, args.foreign, args.source, args.version, update=args.update)
    except VendorError as exc:
        _err(t(exc.code, lang, **exc.params))
        return 2
    if as_json:
        print(_dump(manifest))
    else:
        where = str(Path(args.dest) / ("gart" if manifest["role"] == "package" else manifest["source"]))
        print(t("cli.vendor.done", lang, count=len(manifest["files"]), path=where,
                source=manifest["source"], version=manifest["version"]))
    return 0


def _migrate(args: Any, registry: Registry, lang: str) -> int:
    artifact = _artifact(args.file, lang)
    table = _migrations(args.migrations, lang) if args.migrations else Migrations({})
    try:
        result = migrate(artifact, args.to, registry, table)
    except MigrationError as exc:
        _err(format_error(exc, lang))
        for e in exc.errors:
            _err(format_error(e, lang))
        return 1
    print(_dump(result))
    return 0


def _fingerprints(args: Any, registry: Registry, lang: str) -> int:
    folder = Path(registry._folder)
    if args.check:
        # Schemas and kinds are checked first: an invalid schema or a duplicate kind is a SchemaError (exit 2), and the 1
        # is left for fingerprints that do not match.
        registry.kinds()
        for name in registry.names():
            registry.schema(name)
        try:
            registry.check()
        except SchemaError as exc:
            _err(str(exc))
            return 1
        print(t("cli.fingerprints.ok", lang))
        return 0
    if args.write:
        # Every schema is checked before the file is touched: a fingerprint of an invalid schema is no guarantee.
        for name in registry.names():
            registry.schema(name)
        prints = registry.fingerprints()
        target = folder / FINGERPRINTS
        try:
            target.write_text(json.dumps(prints, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
        except OSError as exc:
            _err(t("cli.write_failed", lang, path=str(target), error=exc))
            return 2
        print(t("cli.fingerprints.written", lang, count=len(prints), path=str(target)))
        return 0
    print(_dump(registry.fingerprints()))
    return 0


def _run(args: Any, lang: str, as_json: bool) -> int:
    command = args.command
    if command == "hash":
        if args.bytes:
            try:
                digest = file_hash(args.file)
            except OSError as exc:
                _err(t("cli.read_failed", lang, path=args.file, error=exc))
                return 2
            print(digest)
        else:
            print(content_hash(_artifact(args.file, lang)))
        return 0
    if command == "ref":
        artifact = _artifact(args.file, lang)
        _kind(artifact, lang)
        try:
            print(_dump(artifact_ref(artifact)))
        except CanonError as exc:
            _err(format_error(exc, lang))
            return 1
        return 0
    if command == "vendor":
        return _vendor(args, lang, as_json)
    schemas = getattr(args, "schemas", None)
    if schemas is None:
        schemas = DEFAULT_SCHEMAS
    elif not schemas:
        _err(t("cli.schemas_empty", lang))
        raise _Exit(2)
    registry = Registry(schemas, owner=getattr(args, "owner", None))
    if command == "validate":
        return _validate(args, registry, lang, as_json)
    if command == "migrate":
        return _migrate(args, registry, lang)
    if command == "list":
        kinds = registry.kinds()
        print(_dump(kinds) if as_json else "\n".join(kinds))
        return 0
    if command == "show":
        print(_dump(registry.schema(args.kind)))
        return 0
    return _fingerprints(args, registry, lang)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    lang = _prescan_lang(argv)
    try:
        args = _parser(lang).parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 2
    lang = getattr(args, "lang", None) or lang
    try:
        return _run(args, lang, getattr(args, "json", False))
    except _Exit as exc:
        return exc.code
    except SchemaError as exc:
        _err(str(exc))  # English only: SchemaError has no code (Q-34)
        return 2
