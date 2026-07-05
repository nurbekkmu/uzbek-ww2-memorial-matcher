"""
Finds duplicate records in a scraped soldiers CSV.

The archive indexes one person across many document collections (award
sheet, hospital record, memory book...), so the same soldier shows up
multiple times. This checks three levels of "same person":

  1. same profile link            - definitely the same record
  2. same name + birth year       - probably the same person
  3. same name + year + details   - same person, same document

Writes all suspected duplicates with their reason to a review CSV.

Usage:
    python dedupe.py data/mirzachul_soldiers.csv
"""

import argparse
import csv
import os
from collections import defaultdict


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_csv", help="csv produced by scraper.py")
    parser.add_argument("-o", "--output", default=None,
                        help="where to save duplicates (default: <input>_duplicates.csv)")
    args = parser.parse_args()

    output = args.output or os.path.splitext(args.input_csv)[0] + "_duplicates.csv"

    with open(args.input_csv, "r", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    print(f"Total rows in CSV: {len(rows)}")

    # Check by profile link
    seen_links = defaultdict(list)
    for i, row in enumerate(rows):
        link = row.get("Profile Link", "").strip()
        seen_links[link].append(i)

    link_dupes = {k: v for k, v in seen_links.items() if len(v) > 1}
    print(f"Duplicate profile links: {len(link_dupes)}")

    # Check by name + birth year
    seen_name_year = defaultdict(list)
    for i, row in enumerate(rows):
        name = row.get("Full Name", "").strip().lower()
        year = row.get("Year of Birth", "").strip()
        seen_name_year[f"{name}|{year}"].append(i)

    name_dupes = {k: v for k, v in seen_name_year.items() if len(v) > 1}
    print(f"Duplicate name + birth year: {len(name_dupes)}")

    # Check by name + birth year + service details
    seen_full = defaultdict(list)
    for i, row in enumerate(rows):
        name    = row.get("Full Name", "").strip().lower()
        year    = row.get("Year of Birth", "").strip()
        service = row.get("Service Details", "").strip().lower()
        seen_full[f"{name}|{year}|{service}"].append(i)

    full_dupes = {k: v for k, v in seen_full.items() if len(v) > 1}
    print(f"Duplicate name + birth year + service details: {len(full_dupes)}")

    # Combine all duplicate row indices
    all_dupe_indices = set()
    for dupes in (link_dupes, name_dupes, full_dupes):
        for indices in dupes.values():
            all_dupe_indices.update(indices)

    if not all_dupe_indices:
        print("No duplicates found — the CSV is clean.")
        return

    with open(output, "w", newline="", encoding="utf-8-sig") as f:
        fieldnames = ["Duplicate Type", "Full Name", "Year of Birth",
                      "Service Details", "Profile Link"]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for i in sorted(all_dupe_indices):
            row = rows[i].copy()
            link    = row.get("Profile Link", "").strip()
            name    = row.get("Full Name", "").strip().lower()
            year    = row.get("Year of Birth", "").strip()
            service = row.get("Service Details", "").strip().lower()

            reasons = []
            if link in link_dupes:
                reasons.append("profile link")
            if f"{name}|{year}" in name_dupes:
                reasons.append("name+year")
            if f"{name}|{year}|{service}" in full_dupes:
                reasons.append("name+year+service")
            row["Duplicate Type"] = ", ".join(reasons)
            writer.writerow(row)

    print(f"Duplicates saved to {output}")


if __name__ == "__main__":
    main()
