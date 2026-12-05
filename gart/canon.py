"""Canonical JSON (RFC 8785, JCS) and content hashes, stdlib only.

DDD invariants 9 and 14. Own input restrictions on top of JCS: integers and floats outside +-(2^53-1), `NaN`, `Infinity`,
`-0` and duplicate object keys are rejected. `loads_strict` reads with those rules; `canonical_bytes` enforces
the same on a Python value.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
from typing import Any

MAX_SAFE_INT = 2**53 - 1
MAX_DEPTH = 256  # arrays/objects nested deeper are canon.depth on every interpreter, not only where the stack runs out
_MAX_SHOWN_BITS = 2048  # longer integers are not turned into text: str() raises past the interpreter's digit limit (>= 640)
_ESCAPES = {'"': '\\"', "\\": "\\\\", "\b": "\\b", "\t": "\\t", "\n": "\\n", "\f": "\\f", "\r": "\\r"}


class CanonError(ValueError):
    """A value or text the canon rejects. `code` is the stable catalog key; `path` is a JSON Pointer or "".

    Errors raised while parsing in `loads_strict` by the parse hooks (duplicate key, numbers, constants) cannot know
    their location and carry `path` "". Bad strings and keys found later do carry it: a string, its own pointer; a key
    with a lone surrogate, the pointer of the parent object, as a pointer to the key would contain the surrogate.
    """

    def __init__(self, code: str, reason: str, path: str = "", *, params: dict | None = None) -> None:
        super().__init__(f"{reason} at {path!r}" if path else reason)
        self.code = code
        self.path = path
        self.params = dict(params or {})  # the values the catalog text needs (gart.i18n)


def _int_text(value: int) -> str:
    """`value` for a message: its digits, or only its sign and length in bits when it is huge."""
    if value.bit_length() <= _MAX_SHOWN_BITS:
        return str(value)
    return f"{'-' if value < 0 else ''}<{value.bit_length()} bits>"


def _key_text(key: Any) -> str:
    """`repr` of a key that is not a string, for a message; it never fails on a huge integer in it."""
    if isinstance(key, int) and key.bit_length() > _MAX_SHOWN_BITS:
        return _int_text(int(key))
    try:
        return repr(key)
    except ValueError:  # e.g. a tuple holding an integer past the digit limit
        return f"<{type(key).__name__}>"


def _check_int(value: int, path: str = "") -> int:
    if abs(value) > MAX_SAFE_INT:
        text = _int_text(value)
        raise CanonError("canon.int_range", f"integer outside +-(2^53-1): {text}", path, params={"value": text})
    return value


def _check_float(value: float, path: str = "") -> float:
    if math.isnan(value):
        raise CanonError("canon.nan", "NaN is not allowed", path)
    if math.isinf(value):
        raise CanonError("canon.infinity", "infinity is not allowed (or the number overflows a double)", path)
    if value == 0 and math.copysign(1.0, value) < 0:
        raise CanonError("canon.negative_zero", "negative zero is not allowed", path)
    if abs(value) > MAX_SAFE_INT:
        raise CanonError("canon.int_range", f"number outside +-(2^53-1): {value!r}", path, params={"value": repr(value)})
    return value


def _parse_int(text: str) -> int:
    if len(text.lstrip("-")) > 16:
        raise CanonError("canon.int_range", f"integer outside +-(2^53-1): {text[:20]}...", params={"value": text[:20] + "..."})
    value = int(text)
    if value == 0 and text.startswith("-"):
        raise CanonError("canon.negative_zero", "negative zero is not allowed: -0")
    return _check_int(value)


def _parse_float(text: str) -> float:
    return _check_float(float(text))


def _parse_constant(name: str) -> Any:
    code = "canon.nan" if name == "NaN" else "canon.infinity"
    raise CanonError(code, f"{name} is not allowed", params={"name": name})


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            _check_utf8(key, "")  # the message carries the key: it must be encodable
            raise CanonError("canon.duplicate_key", f"duplicate object key {key!r}", params={"key": key})
        result[key] = value
    return result


_BRACKETS = re.compile(r'"(?:[^"\\]|\\.)*"|[\[\]{}]', re.DOTALL)


def _check_text_depth(text: str) -> None:
    """Reject text with more than MAX_DEPTH nested arrays/objects, skipping the content of strings."""
    depth = 0
    for match in _BRACKETS.finditer(text):
        token = match.group()
        if token in "[{":
            depth += 1
            if depth > MAX_DEPTH:
                raise _depth_error("")
        elif token in "]}":
            depth -= 1


def loads_strict(text: str) -> Any:
    """Parse JSON `text`, rejecting duplicate keys, NaN/Infinity, -0 and out-of-range numbers.

    Errors from the parse hooks (duplicate key, numbers, constants) carry `path` "" (the hooks do not know where they
    are). A lone surrogate in a string carries the JSON Pointer of that string; in a key, the pointer of the parent
    object (a pointer to the key would contain the surrogate).
    """
    if not isinstance(text, str):
        raise CanonError("canon.type", f"text is not a string: {type(text).__name__}",
                         params={"detail": f"text is not a string: {type(text).__name__}"})
    _check_text_depth(text)  # json.loads (C scanner, 3.12+) then nests at most MAX_DEPTH
    try:
        value = json.loads(
            text,
            object_pairs_hook=_pairs,
            parse_constant=_parse_constant,
            parse_int=_parse_int,
            parse_float=_parse_float,
        )
        _check_strings(value)
        return value
    except json.JSONDecodeError as exc:
        raise CanonError("canon.syntax", f"invalid JSON: {exc.msg} (line {exc.lineno}, column {exc.colno})",
                         params={"msg": exc.msg, "line": exc.lineno, "column": exc.colno}) from None


def _number(value: float) -> str:
    """ECMAScript Number.prototype.toString for a finite, non-negative-zero double."""
    if value == 0:
        return "0"
    sign = "-" if value < 0 else ""
    mantissa, _, exp = repr(abs(value)).partition("e")
    whole, _, frac = mantissa.partition(".")
    if frac == "0":
        frac = ""
    digits = (whole + frac).lstrip("0")
    # value = 0.DIGITS x 10^n, with DIGITS the shortest round-trip digits (repr, like ES).
    n = len(whole) + (int(exp) if exp else 0)
    if whole == "0":
        n -= len(frac) - len(frac.lstrip("0")) + 1
    digits = digits.rstrip("0")
    k = len(digits)
    if k <= n <= 21:
        out = digits + "0" * (n - k)
    elif 0 < n <= 21:
        out = digits[:n] + "." + digits[n:]
    elif -6 < n <= 0:
        out = "0." + "0" * -n + digits
    else:
        e = n - 1
        out = digits[0] + ("." + digits[1:] if k > 1 else "") + "e" + ("+" if e >= 0 else "-") + str(abs(e))
    return sign + out


def _check_utf8(text: str, path: str) -> None:
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        raise CanonError("canon.type", "string has a lone surrogate (not valid UTF-8)", path,
                         params={"detail": "string has a lone surrogate (not valid UTF-8)"}) from None


def _pointer(path: str, key: str) -> str:
    return f"{path}/{key.replace('~', '~0').replace('/', '~1')}"


def _depth_error(path: str) -> CanonError:
    return CanonError("canon.depth", f"value nested too deeply (more than {MAX_DEPTH} levels)", path, params={"limit": MAX_DEPTH})


def _check_strings(value: Any) -> None:
    stack = [(value, "", 0)]
    while stack:
        item, path, depth = stack.pop()
        if isinstance(item, (list, dict)) and depth >= MAX_DEPTH:
            raise _depth_error(path)
        if isinstance(item, str):
            _check_utf8(item, path)
        elif isinstance(item, list):
            stack.extend((child, f"{path}/{i}", depth + 1) for i, child in enumerate(item))
        elif isinstance(item, dict):
            for key, child in dict.items(item):
                _check_utf8(key, path)
                stack.append((child, _pointer(path, key), depth + 1))


def _entries(value: dict, path: str) -> dict[str, Any]:
    """What the object `value` stores, keyed by plain `str`; `CanonError` for other keys or two equal as `str`.

    Read with `dict.items` and `str.__str__`: what a subclass redefines (`items`, `__getitem__`, `__str__`...) does not count.
    """
    result: dict[str, Any] = {}
    for key, child in dict.items(value):
        if not isinstance(key, str):
            detail = f"object key is not a string: {_key_text(key)}"
            raise CanonError("canon.type", detail, path, params={"detail": detail})
        key = str.__str__(key)
        if key in result:
            _check_utf8(key, path)  # as in `_pairs`
            raise CanonError("canon.duplicate_key", f"duplicate object key {key!r}", path, params={"key": key})
        result[key] = child
    return result


def _string(text: str, path: str) -> str:
    _check_utf8(text, path)
    out = []
    for ch in text:
        if ch in _ESCAPES:
            out.append(_ESCAPES[ch])
        elif ch < " ":
            out.append(f"\\u{ord(ch):04x}")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def _emit(root: Any) -> str:
    """Canonical text of `root`. Iterative with an explicit stack: only MAX_DEPTH decides, never the Python stack."""
    out: list[str] = []
    # Tasks: ("v", value, path, depth) emit a value; ("k", key, path) emit an object key; ("t", text) literal text.
    stack: list[tuple] = [("v", root, "", 0)]
    while stack:
        task = stack.pop()
        if task[0] == "t":
            out.append(task[1])
            continue
        if task[0] == "k":
            out.append(_string(task[1], task[2]))
            continue
        _, value, path, depth = task
        if value is None:
            out.append("null")
        elif value is True:
            out.append("true")
        elif value is False:
            out.append("false")
        elif isinstance(value, int):
            out.append(str(_check_int(int(value), path)))
        elif isinstance(value, float):
            out.append(_number(_check_float(float(value), path)))
        elif isinstance(value, str):
            out.append(_string(value, path))
        elif isinstance(value, (list, tuple, dict)):
            if depth >= MAX_DEPTH:
                raise _depth_error(path)
            pending: list[tuple] = []  # in emission order, pushed reversed
            if isinstance(value, dict):
                entries = _entries(value, path)
                for i, key in enumerate(sorted(entries, key=lambda k: k.encode("utf-16-be", "surrogatepass"))):
                    if i:
                        pending.append(("t", ","))
                    pending.append(("k", key, path))
                    pending.append(("t", ":"))
                    pending.append(("v", entries[key], _pointer(path, key), depth + 1))
                opener, closer = "{", "}"
            else:
                for i, item in enumerate(value):
                    if i:
                        pending.append(("t", ","))
                    pending.append(("v", item, f"{path}/{i}", depth + 1))
                opener, closer = "[", "]"
            out.append(opener)
            stack.append(("t", closer))
            stack.extend(reversed(pending))
        else:
            raise CanonError("canon.type", f"not a JSON type: {type(value).__name__}", path,
                             params={"detail": f"not a JSON type: {type(value).__name__}"})
    return "".join(out)


def canonical_bytes(obj: Any) -> bytes:
    """The RFC 8785 (JCS) UTF-8 bytes of `obj`, or `CanonError` saying why it is not canonicalizable."""
    return _emit(obj).encode("utf-8")


def content_hash(obj: Any) -> str:
    """`sha256:<hex>` of the canonical bytes of `obj` without its top-level `meta` (invariant 14)."""
    if isinstance(obj, dict):
        obj = _entries(obj, "")
        obj.pop("meta", None)
    return "sha256:" + hashlib.sha256(canonical_bytes(obj)).hexdigest()


def file_hash(path: str | os.PathLike[str]) -> str:
    """`sha256:<hex>` of the bytes of the file at `path`, as they are."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return "sha256:" + digest.hexdigest()
