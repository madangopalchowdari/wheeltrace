"""Strict JSON decoding and field-by-field validation.

Input is untrusted. Every reader states what it accepts, and anything else is an
EvidenceError that carries a stable code and a location, never the offending value.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from enum import StrEnum
from typing import Any, NoReturn

MAX_DOCUMENT_BYTES = 64 * 1024 * 1024
MAX_FILES = 100_000
MAX_OBSERVATIONS = 10_000
MAX_INT = 2**53 - 1  # exact in every JSON implementation

_SAFE_KEY = re.compile(r"[A-Za-z0-9_-]{1,40}")


class EvidenceError(ValueError):
    """Invalid input. str() is safe to print: it holds a code and a field path only."""

    def __init__(self, code: str, path: str = "$", hint: str = "") -> None:
        self.code = code
        self.path = path
        self.hint = hint
        super().__init__(f"{code} at {path}" + (f": {hint}" if hint else ""))


def decode_json(data: bytes) -> object:
    """Decode UTF-8 JSON, rejecting duplicate keys, NaN and runaway nesting."""
    if len(data) > MAX_DOCUMENT_BYTES:
        raise EvidenceError("too_large")

    def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result = dict(pairs)
        if len(result) != len(pairs):
            raise EvidenceError("duplicate_key")
        return result

    def nonfinite(_: str) -> NoReturn:
        raise EvidenceError("nonfinite_number")

    try:
        result: object = json.loads(
            data.decode("utf-8"), object_pairs_hook=unique, parse_constant=nonfinite
        )
    except UnicodeDecodeError:
        raise EvidenceError("not_utf8") from None
    except RecursionError:
        raise EvidenceError("too_deep") from None
    except EvidenceError:
        raise
    except ValueError:  # includes JSONDecodeError and oversized integer literals
        raise EvidenceError("not_json") from None
    return result


class Fields:
    """Reads one mapping. finish() rejects whatever was not asked for."""

    def __init__(self, value: object, path: str = "$") -> None:
        if not isinstance(value, dict):
            raise EvidenceError("not_an_object", path)
        self._data: dict[str, object] = value
        self._used: set[str] = set()
        self.path = path

    def at(self, name: str) -> str:
        return f"{self.path}.{name}"

    def has(self, name: str) -> bool:
        return name in self._data

    def raw(self, name: str) -> object:
        self._used.add(name)
        if name not in self._data:
            raise EvidenceError("missing_field", self.at(name))
        return self._data[name]

    def optional[T](self, name: str, read: Callable[[str], T]) -> T | None:
        """Absent and null both mean 'not recorded'."""
        self._used.add(name)
        return None if self._data.get(name) is None else read(name)

    def text(self, name: str, pattern: re.Pattern[str], hint: str = "") -> str:
        return check_text(self.raw(name), pattern, self.at(name), hint)

    def integer(self, name: str, low: int = 0, high: int = MAX_INT, hint: str = "") -> int:
        value = self.raw(name)
        if type(value) is not int:  # bool is an int subclass and must not pass
            raise EvidenceError("not_an_integer", self.at(name), hint)
        if not low <= value <= high:
            raise EvidenceError("out_of_range", self.at(name), hint)
        return value

    def boolean(self, name: str, hint: str = "") -> bool:
        value = self.raw(name)
        if type(value) is not bool:
            raise EvidenceError("not_a_boolean", self.at(name), hint)
        return value

    def choice[E: StrEnum](self, name: str, options: type[E]) -> E:
        value = self.raw(name)
        allowed = [option.value for option in options]
        if not isinstance(value, str) or value not in allowed:
            raise EvidenceError("unsupported_value", self.at(name), "use " + " or ".join(allowed))
        return options(value)

    def array(self, name: str, limit: int = MAX_FILES) -> list[object]:
        value = self.raw(name)
        if not isinstance(value, list):
            raise EvidenceError("not_an_array", self.at(name))
        if len(value) > limit:
            raise EvidenceError("too_many_items", self.at(name))
        return value

    def texts(self, name: str, pattern: re.Pattern[str], hint: str = "") -> tuple[str, ...]:
        path = self.at(name)
        values = tuple(
            check_text(value, pattern, f"{path}[{index}]", hint)
            for index, value in enumerate(self.array(name))
        )
        if len(set(values)) != len(values):
            raise EvidenceError("duplicate_item", path)
        return values

    def finish(self) -> None:
        for name in self._data:
            if name not in self._used:
                # Echo the key only when it is harmless. A key can carry private text too.
                shown = name if _SAFE_KEY.fullmatch(name) else "<unprintable>"
                raise EvidenceError("unknown_field", self.at(shown))


def check_text(value: object, pattern: re.Pattern[str], path: str, hint: str = "") -> str:
    if not isinstance(value, str):
        raise EvidenceError("not_a_string", path, hint)
    if not pattern.fullmatch(value):
        raise EvidenceError("invalid_text", path, hint)
    return value


def encode_json(document: object) -> str:
    """Compact JSON with stable key order (insertion order) and no trailing newline."""
    return json.dumps(document, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
