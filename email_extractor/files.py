"""Reading website lists and writing results."""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass
from pathlib import Path

from .core import SiteResult

COLUMN_NAMES = ("website", "websites", "url", "urls", "domain", "site", "web",
                "homepage", "website url", "company website", "link")
HEADERS = ["email", "website", "type", "source", "found_on", "mail_domain"]


@dataclass
class Table:
    headers: list[str]
    rows: list[list[str]]

    def column(self, name: str) -> list[str]:
        i = self.headers.index(name)
        return [row[i].strip() if i < len(row) else "" for row in self.rows]

    def guess_column(self) -> str | None:
        lookup = {re.sub(r"[_\-\s]+", " ", h).strip().lower(): h for h in reversed(self.headers)}
        return next((lookup[n] for n in COLUMN_NAMES if n in lookup), None)


def _decode(path) -> str:
    raw = Path(path).read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", "replace")


def read_csv(path) -> Table:
    text = _decode(path)
    first = text.split("\n", 1)[0]
    delimiter = max(",;\t|", key=first.count)
    rows = [r for r in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter) if any(r)]
    if not rows:
        raise ValueError("The file is empty.")
    return Table([h.strip() for h in rows[0]], rows[1:])


def parse_list(text: str) -> list[str]:
    return list(dict.fromkeys(x for x in re.split(r"[\s,;]+", text) if x))


def read_exclusions(path) -> frozenset[str]:
    """One email or domain per line. Lines starting with # are notes."""
    lines = (line.strip().lower() for line in _decode(path).splitlines())
    return frozenset(line.lstrip("@") for line in lines if line and not line.startswith("#"))


def email_rows(results: list[SiteResult]) -> list[list[str]]:
    return [[e.email, r.website, e.kind, e.source, e.page, e.domain_status]
            for r in results for e in r.emails]


def _write(path, headers, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows([headers, *rows])


def save_emails(path, results: list[SiteResult]) -> None:
    rows = email_rows(results)
    if str(path).lower().endswith(".json"):
        data = [dict(zip(HEADERS, row)) for row in rows]
        Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False), "utf-8")
    else:
        _write(path, HEADERS, rows)


def save_merged(path, table: Table, column: str, results: dict[str, SiteResult]) -> None:
    """Write the original table with 'emails' and 'email_status' columns added."""
    width, rows = len(table.headers), []
    for row, site in zip(table.rows, table.column(column)):
        result = results.get(site)
        padded = (row + [""] * width)[:max(width, len(row))]
        rows.append(padded + [", ".join(e.email for e in result.emails) if result else "",
                              result.status if result else ""])
    _write(path, table.headers + ["emails", "email_status"], rows)
