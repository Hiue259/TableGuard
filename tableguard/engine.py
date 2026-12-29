"""CSV contract validation and privacy-minimized diagnostics."""
from __future__ import annotations

import csv
import datetime as dt
import json
import re
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import TextIO

TYPES = {"string", "integer", "number", "boolean", "date"}
TOP_KEYS = {"version", "columns", "allow_extra_columns", "unique_keys"}
COLUMN_KEYS = {"name", "type", "nullable", "required_column", "min", "max", "enum", "min_length", "max_length"}
DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,5})?\Z")
INTEGER = re.compile(r"[+-]?[0-9]+\Z")
ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")


class ContractError(ValueError):
    """Sanitized error for an invalid contract."""


def reject_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ContractError("Duplicate JSON property.")
        result[key] = value
    return result


def reject_constant(_):
    raise ContractError("Non-finite JSON number.")


def number(value, integer=False):
    if not isinstance(value, str) or len(value) > 512:
        raise ValueError
    if not (INTEGER if integer else DECIMAL).fullmatch(value):
        raise ValueError
    try:
        result = Decimal(value)
    except InvalidOperation:
        raise ValueError from None
    if not result.is_finite() or abs(result.adjusted()) > 100_000:
        raise ValueError
    return result


def checked_limit(value):
    if type(value) not in (int, Decimal):
        raise ContractError("Range limits must be JSON numbers.")
    try:
        return number(str(value))
    except ValueError:
        raise ContractError("Range limit exceeds supported numeric precision/exponent.") from None


def parse_contract(raw):
    """Reject unknown options rather than silently skipping checks."""
    if not isinstance(raw, dict) or set(raw) - TOP_KEYS:
        raise ContractError("Contract root contains unknown properties or is not an object.")
    if type(raw.get("version")) is not int or raw["version"] != 1:
        raise ContractError("Expected contract version 1.")
    extra = raw.get("allow_extra_columns", False)
    if type(extra) is not bool:
        raise ContractError("allow_extra_columns must be boolean.")
    cols = raw.get("columns")
    if not isinstance(cols, list) or not 1 <= len(cols) <= 1024:
        raise ContractError("columns must be an array of 1–1024 column definitions.")
    specs = {}
    for i, spec in enumerate(cols, 1):
        if not isinstance(spec, dict) or set(spec) - COLUMN_KEYS:
            raise ContractError(f"Invalid or unknown properties in column definition {i}.")
        name = spec.get("name")
        typ = spec.get("type")
        if not isinstance(name, str) or not name.strip() or name in specs:
            raise ContractError(f"Missing, blank or duplicate name in column definition {i}.")
        if not isinstance(typ, str) or typ not in TYPES:
            raise ContractError(f"Unsupported type in column definition {i}.")
        copy = dict(spec)
        for flag, default in (("nullable", False), ("required_column", True)):
            val = copy.get(flag, default)
            if type(val) is not bool:
                raise ContractError(f"Invalid boolean flag in column definition {i}.")
            copy[flag] = val
        for field in ("min", "max"):
            if field in copy:
                if typ not in {"integer", "number"}:
                    raise ContractError(f"Numeric range on nonnumeric column definition {i}.")
                copy[field] = checked_limit(copy[field])
        if "min" in copy and "max" in copy and copy["min"] > copy["max"]:
            raise ContractError(f"Reversed numeric range in column definition {i}.")
        for field in ("min_length", "max_length"):
            if field in copy:
                if typ != "string" or type(copy[field]) is not int or not 0 <= copy[field] <= 1_048_576:
                    raise ContractError(f"Invalid string length in column definition {i}.")
        if "min_length" in copy and "max_length" in copy and copy["min_length"] > copy["max_length"]:
            raise ContractError(f"Reversed string length range in column definition {i}.")
        if "enum" in copy:
            enum = copy["enum"]
            if (not isinstance(enum, list) or not enum or len(enum) > 10_000 or
                    any(not isinstance(v, str) or not v.strip() for v in enum)):
                raise ContractError(f"enum must contain nonblank strings in column definition {i}.")
            copy["enum"] = frozenset(enum)
        specs[name] = copy

    keys = raw.get("unique_keys", [])
    if not isinstance(keys, list) or len(keys) > 32:
        raise ContractError("unique_keys must be an array of at most 32 arrays.")
    unique_keys = []
    for i, key in enumerate(keys, 1):
        if (not isinstance(key, list) or not key or
                any(not isinstance(n, str) or n not in specs for n in key) or len(set(key)) != len(key) or
                any(not specs[n]["required_column"] or specs[n]["nullable"] for n in key)):
            raise ContractError(f"Unique key {i} must reference distinct required nonnullable columns.")
        # Ordering doesn't alter uniqueness; don't permit duplicate checks.
        if any(set(key) == set(prev) for prev in unique_keys):
            raise ContractError(f"Duplicate unique key definition {i}.")
        unique_keys.append(tuple(key))
    return specs, extra, unique_keys


def load_contract(stream: TextIO):
    try:
        data = stream.read(2 * 1024 * 1024 + 1)
        if len(data) > 2 * 1024 * 1024:
            raise ContractError("Contract exceeds 2 Mi characters.")
        raw = json.loads(data, parse_float=Decimal, parse_constant=reject_constant,
                         object_pairs_hook=reject_duplicate_keys)
    except ContractError:
        raise
    except (json.JSONDecodeError, ValueError, OSError, RecursionError, UnicodeError, InvalidOperation):
        raise ContractError("Contract is unreadable or invalid JSON.") from None
    return parse_contract(raw)


@dataclass
class Report:
    max_samples: int = 20

    def __post_init__(self):
        self.counts = Counter()
        self.samples = []
        self.rows_scanned = 0
        self.rows_with_violations = 0
        self.columns = 0
        self.complete = True
        self.operational_error = False

    def issue(self, code, **location):
        self.counts[code] += 1
        if len(self.samples) < self.max_samples:
            self.samples.append({"code": code, **location})

    def as_dict(self):
        return {
            "report_version": 1,
            "status": "error" if self.operational_error else ("failed" if self.counts else "passed"),
            "complete": self.complete,
            "data_rows_scanned": self.rows_scanned,
            "data_rows_with_violations": self.rows_with_violations,
            "header_columns": self.columns,
            "violation_count": sum(self.counts.values()),
            "counts": dict(sorted(self.counts.items())),
            "samples": self.samples,
            "samples_omitted": max(0, sum(self.counts.values()) - len(self.samples)),
        }


def value_checks(value, spec):
    if not value.strip():
        return [] if spec["nullable"] else ["blank_required"]
    errors = []
    typ = spec["type"]
    typed = None
    if typ in {"integer", "number"}:
        try:
            typed = number(value, integer=typ == "integer")
        except ValueError:
            errors.append("invalid_" + typ)
    elif typ == "boolean" and value not in {"true", "false"}:
        errors.append("invalid_boolean")
    elif typ == "date":
        try:
            if not ISO_DATE.fullmatch(value):
                raise ValueError
            dt.date.fromisoformat(value)
        except ValueError:
            errors.append("invalid_date")
    if typed is not None:
        if "min" in spec and typed < spec["min"]:
            errors.append("below_min")
        if "max" in spec and typed > spec["max"]:
            errors.append("above_max")
    if "enum" in spec and value not in spec["enum"]:
        errors.append("not_in_enum")
    if "min_length" in spec and len(value) < spec["min_length"]:
        errors.append("too_short")
    if "max_length" in spec and len(value) > spec["max_length"]:
        errors.append("too_long")
    return errors


def validate_csv(stream: TextIO, contract, *, delimiter=",", max_rows=100_000, max_samples=20):
    """Read at most max_rows plus a lookahead record. No values or header text returned."""
    specs, allow_extra, keys = contract
    report = Report(max_samples)
    reader = csv.reader(stream, delimiter=delimiter, strict=True)
    try:
        header = next(reader, None)
        if not header:
            report.issue("missing_header")
            report.complete = False
            return report
        report.columns = len(header)
        if len(header) > 1024:
            report.issue("column_limit_exceeded")
            report.operational_error = True
            report.complete = False
            return report
        indices = {}
        for i, name in enumerate(header, 1):
            if not name.strip():
                report.issue("blank_header", column=i)
            elif name in indices:
                report.issue("duplicate_header", column=i, first_column=indices[name] + 1)
            else:
                indices[name] = i - 1
            if name not in specs and not allow_extra:
                report.issue("unexpected_column", column=i)
        for i, (name, spec) in enumerate(specs.items(), 1):
            if name not in indices and spec["required_column"]:
                report.issue("missing_column", contract_column=i)
        if report.counts:
            # Row checks would be misleading against ambiguous/incomplete headers.
            report.complete = False
            return report

        # Limit retained key bytes to protect against pathological wide unique keys.
        # Counts bytes approximately (UTF-8 encoded strings plus references).
        seen = [{} for _ in keys]
        retained_bytes = 0
        for row_no, row in enumerate(reader, 1):
            if row_no > max_rows:
                report.issue("row_limit_exceeded")
                report.operational_error = True
                report.complete = False
                break
            report.rows_scanned += 1
            before = sum(report.counts.values())
            if len(row) != len(header):
                report.issue("row_width_mismatch", row=row_no)
            else:
                invalid = set()
                for name, spec in specs.items():
                    if name not in indices:
                        continue
                    for code in value_checks(row[indices[name]], spec):
                        invalid.add(name)
                        report.issue(code, row=row_no, column=indices[name] + 1)
                for key_no, (key, observed) in enumerate(zip(keys, seen), 1):
                    if any(n in invalid for n in key):
                        continue
                    values = tuple(row[indices[n]] for n in key)
                    if values in observed:
                        report.issue("duplicate_key", row=row_no, key=key_no, first_row=observed[values])
                    else:
                        retained_bytes += sum(len(v.encode("utf-8")) + 128 for v in values) + 128
                        if retained_bytes > 64 * 1024 * 1024:
                            report.issue("unique_key_memory_budget_exceeded", row=row_no)
                            report.operational_error = True
                            report.complete = False
                            break
                        observed[values] = row_no
            if sum(report.counts.values()) != before:
                report.rows_with_violations += 1
            if not report.complete:
                break
    except (csv.Error, UnicodeError, OSError):
        report.issue("csv_read_error")
        report.operational_error = True
        report.complete = False
    return report
