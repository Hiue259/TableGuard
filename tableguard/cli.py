"""Command-line entry point with sanitized diagnostics."""
import argparse
import csv
import json
import os
import stat
import sys

from . import __version__
from .engine import ContractError, load_contract, validate_csv


def bounded_integer(low, high):
    def parse(value):
        try:
            result = int(value)
        except ValueError:
            raise argparse.ArgumentTypeError("expected an integer") from None
        if not low <= result <= high:
            raise argparse.ArgumentTypeError(f"expected an integer in {low}..{high}")
        return result
    return parse


def check_file(path, max_bytes):
    info = os.stat(path)
    if not stat.S_ISREG(info.st_mode) or info.st_size > max_bytes:
        raise OSError("file type or size not supported")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tableguard", description="Check a CSV against a JSON contract without uploading its contents.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("csv_file", help="UTF-8 CSV input (optional BOM)")
    parser.add_argument("--contract", required=True, help="JSON contract file")
    parser.add_argument("--delimiter", choices=[",", ";", "\t", "|"], default=",")
    parser.add_argument("--max-rows", type=bounded_integer(1, 1_000_000), default=100_000)
    parser.add_argument("--max-samples", type=bounded_integer(0, 1000), default=20)
    args = parser.parse_args(argv)
    try:
        check_file(args.contract, 8 * 1024 * 1024)
        with open(args.contract, encoding="utf-8-sig") as stream:
            contract = load_contract(stream)
    except (OSError, UnicodeError):
        print("tableguard: unable to read contract", file=sys.stderr)
        return 2
    except ContractError as exc:
        print(f"tableguard: {exc}", file=sys.stderr)
        return 2
    previous_limit = csv.field_size_limit(1_048_576)
    try:
        check_file(args.csv_file, 128 * 1024 * 1024)
        with open(args.csv_file, encoding="utf-8-sig", newline="") as stream:
            report = validate_csv(stream, contract, delimiter=args.delimiter,
                                  max_rows=args.max_rows, max_samples=args.max_samples)
    except (OSError, UnicodeError):
        print("tableguard: unable to read CSV", file=sys.stderr)
        return 2
    finally:
        csv.field_size_limit(previous_limit)
    print(json.dumps(report.as_dict(), indent=2))
    if report.operational_error:
        return 2
    return 1 if report.counts else 0
