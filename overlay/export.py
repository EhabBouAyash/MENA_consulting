import csv
import os
from pathlib import Path

from notes import slug

COLUMNS = [
    "company_name",
    "fit_measure",
    "contacted",
    "conversion",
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

# Filled in by hand in the spreadsheet; the panel never writes these, so edits survive re-saves.
YES_NO = ("contacted", "conversion")


def yes_no(value):
    return "yes" if str(value or "").strip().lower() in {"yes", "y", "true", "1"} else "no"


def read_rows(path):
    path = Path(path)
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return [dict(r) for r in csv.DictReader(handle)]


def write_rows(path, rows):
    path = Path(path)
    temp = path.with_name(path.name + ".tmp")
    # utf-8-sig so Excel and Numbers open Arabic text correctly.
    with temp.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for item in rows:
            out = {column: item.get(column) or "" for column in COLUMNS}
            for column in YES_NO:
                out[column] = yes_no(out[column])
            writer.writerow(out)
    os.replace(temp, path)


def upsert(path, row):
    """Add the company to the CSV, or replace its existing row. Returns "added" or "updated"."""
    rows = read_rows(path)
    row = {key: value for key, value in row.items() if key not in YES_NO}

    key = slug(row.get("company_name", ""))
    result = "added"
    for index, existing in enumerate(rows):
        if key and slug(existing.get("company_name", "")) == key:
            rows[index] = {**existing, **row}
            result = "updated"
            break
    else:
        rows.append(row)

    write_rows(path, rows)
    return result


def run_tests():
    path = Path(__file__).resolve().parent / "data" / "_test_companies.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    base = {column: "" for column in COLUMNS if column not in YES_NO}
    assert upsert(path, {**base, "company_name": "Acme Bank", "about": "A bank", "fit_measure": "high"}) == "added"
    assert upsert(path, {**base, "company_name": "Cedar Legal", "about": "Lawyers, \"Beirut\""}) == "added"
    rows = read_rows(path)
    assert rows[0]["contacted"] == "no" and rows[0]["conversion"] == "no", rows
    rows[0]["contacted"] = "Yes"
    write_rows(path, rows)
    assert upsert(path, {**base, "company_name": "acme bank", "about": "A Lebanese bank", "email": "info@acme.lb",
                         "fit_measure": "medium", "contacted": "no"}) == "updated"
    rows = read_rows(path)
    assert [r["company_name"] for r in rows] == ["acme bank", "Cedar Legal"], rows
    assert rows[0]["email"] == "info@acme.lb" and rows[1]["about"] == 'Lawyers, "Beirut"', rows
    assert rows[0]["contacted"] == "yes" and rows[0]["fit_measure"] == "medium", rows
    assert list(rows[0].keys()) == COLUMNS
    path.unlink()
    print("export: ok")


if __name__ == "__main__":
    run_tests()
