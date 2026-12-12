import csv
import os
from pathlib import Path

from notes import slug

COLUMNS = [
    "company_name",
    "email",
    "phone_number",
    "about",
    "website",
    "location",
    "number_of_employees",
    "main_product",
    "leverage",
    "outreach_message",
]


def upsert(path, row):
    """Add the company to the CSV, or replace its existing row. Returns "added" or "updated"."""
    path = Path(path)
    rows = []
    if path.exists():
        with path.open(newline="", encoding="utf-8-sig") as handle:
            rows = [dict(r) for r in csv.DictReader(handle)]

    key = slug(row.get("company_name", ""))
    result = "added"
    for index, existing in enumerate(rows):
        if key and slug(existing.get("company_name", "")) == key:
            rows[index] = {**existing, **row}
            result = "updated"
            break
    else:
        rows.append(row)

    temp = path.with_name(path.name + ".tmp")
    # utf-8-sig so Excel and Numbers open Arabic text correctly.
    with temp.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for item in rows:
            writer.writerow({column: item.get(column, "") for column in COLUMNS})
    os.replace(temp, path)
    return result


def run_tests():
    path = Path(__file__).resolve().parent / "data" / "_test_companies.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    base = {column: "" for column in COLUMNS}
    assert upsert(path, {**base, "company_name": "Acme Bank", "about": "A bank"}) == "added"
    assert upsert(path, {**base, "company_name": "Cedar Legal", "about": "Lawyers, \"Beirut\""}) == "added"
    assert upsert(path, {**base, "company_name": "acme bank", "about": "A Lebanese bank", "email": "info@acme.lb"}) == "updated"
    with path.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    assert [r["company_name"] for r in rows] == ["acme bank", "Cedar Legal"], rows
    assert rows[0]["email"] == "info@acme.lb" and rows[1]["about"] == 'Lawyers, "Beirut"', rows
    assert list(rows[0].keys()) == COLUMNS
    path.unlink()
    print("export: ok")


if __name__ == "__main__":
    run_tests()
