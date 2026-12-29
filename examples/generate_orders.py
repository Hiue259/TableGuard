"""Generate deterministic fictional orders and optional known defects."""
import argparse
import csv
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=10_000)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--corrupt", action="store_true")
    args = parser.parse_args()
    if not 5 <= args.rows <= 100_000:
        parser.error("--rows must be in 5..100000")
    # Avoid overwriting an existing file by default; user chooses the location.
    # In examples, delete the old fictional output before rerunning.
    with args.output.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["order_id", "submitted_on", "units", "total_inr", "status", "gift", "note"])
        for i in range(1, args.rows + 1):
            code, date, units, status = f"FAKE-{i:07d}", "2026-12-01", i % 7 + 1, "paid"
            if args.corrupt:
                if i == 2:
                    code = "FAKE-0000001"
                elif i == 3:
                    date = "2026-02-30"
                elif i == 4:
                    units = 0
                elif i == 5:
                    status = "processing"
            writer.writerow([code, date, units, f"{i % 1000}.50", status, "false", ""])


if __name__ == "__main__":
    main()
