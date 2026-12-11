"""Import a CSV into LeadFlow, or validate it without sending data."""
import argparse
import csv
import json
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file")
    parser.add_argument("--url", default="http://127.0.0.1:8080")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    key = os.environ.get("API_KEY", "")
    if not args.dry_run and not key:
        parser.error("Set API_KEY or use --dry-run")
    counts = dict(created=0, duplicates=0, invalid=0, failed=0)
    try:
        with open(args.csv_file, newline="", encoding="utf-8-sig") as source:
            reader = csv.DictReader(source)
            if not {"name", "email"}.issubset(reader.fieldnames or []):
                parser.error("CSV must contain name and email columns")
            seen = set()
            for row in reader:
                name = (row.get("name") or "").strip()
                email = (row.get("email") or "").strip().lower()
                if not name or len(name) > 120 or len(email) > 254 or "@" not in email:
                    counts["invalid"] += 1
                    continue
                if email in seen:
                    counts["duplicates"] += 1
                    continue
                seen.add(email)
                if args.dry_run:
                    counts["created"] += 1
                    continue
                request = Request(args.url.rstrip("/") + "/api/leads",
                    data=json.dumps(dict(name=name, email=email)).encode(),
                    headers={"Content-Type": "application/json", "X-API-Key": key})
                try:
                    with urlopen(request, timeout=15) as response:
                        counts["created" if response.status == 201 else "failed"] += 1
                except HTTPError as error:
                    category = {409: "duplicates", 400: "invalid"}.get(error.code, "failed")
                    counts[category] += 1
                except (URLError, TimeoutError):
                    counts["failed"] += 1
    except (OSError, UnicodeError, csv.Error) as error:
        print(str(error), file=sys.stderr)
        return 2
    print(json.dumps({"dryRun": args.dry_run, **counts}))
    return 1 if counts["invalid"] or counts["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
