#!/usr/bin/env python3
"""Resolve direct countries to delegated national TLDs, on the build host only."""

import re
from html.parser import HTMLParser

from .process import die, run_command

IANA_URL = "https://data.iana.org/TLD/tlds-alpha-by-domain.txt"
ICANN_URL = (
    "https://www.icann.org/resources/pages/string-evaluation-completion-2014-02-19-en"
)
COUNTRY = re.compile(r"[a-z]{2}")
IDN = re.compile(r"xn--[a-z0-9-]{1,59}")


class _Tables(HTMLParser):
    """Read HTML table rows, expanding row/column spans into logical columns."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables = []
        self.depth = 0
        self.rows = None
        self.cells = None
        self.cell = None
        self.spans = {}

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.depth += 1
            if self.depth == 1:
                self.rows = []
                self.spans = {}
        elif self.depth == 1:
            if tag == "tr":
                self.cells = []
            elif tag in ("td", "th") and self.cells is not None:
                attrs = dict(attrs)
                self.cell = (
                    [],
                    int(attrs.get("rowspan", 1)),
                    int(attrs.get("colspan", 1)),
                )
            elif tag == "br" and self.cell is not None:
                self.cell[0].append(" ")

    def handle_data(self, data):
        if self.depth == 1 and self.cell is not None:
            self.cell[0].append(data)

    def handle_endtag(self, tag):
        if self.depth == 1:
            if tag in ("td", "th") and self.cell is not None:
                self.cells.append(self.cell)
                self.cell = None
            elif tag == "tr" and self.cells is not None:
                row = {i: value for i, (value, _) in self.spans.items()}
                self.spans = {
                    i: (value, remaining - 1)
                    for i, (value, remaining) in self.spans.items()
                    if remaining > 1
                }
                i = 0
                for parts, height, width in self.cells:
                    while i in row:
                        i += 1
                    value = " ".join(" ".join(parts).lower().split())
                    for _ in range(width):
                        row[i] = value
                        if height > 1:
                            self.spans[i] = (value, height - 1)
                        i += 1
                if row:
                    self.rows.append([row.get(i, "") for i in range(max(row) + 1)])
                self.cells = None
            elif tag == "table":
                self.tables.append(self.rows)
                self.rows = None
        if tag == "table" and self.depth:
            self.depth -= 1


def _validate(mapping):
    if not isinstance(mapping, dict) or len(mapping) < 200:
        raise ValueError("incomplete country-domain mapping")
    if (
        sum(
            isinstance(v, list)
            and any(isinstance(x, str) and IDN.fullmatch(x) for x in v)
            for v in mapping.values()
        )
        < 30
    ):
        raise ValueError("incomplete IDN country-domain mapping")
    for country, domains in mapping.items():
        if (
            not COUNTRY.fullmatch(country)
            or not isinstance(domains, list)
            or not domains
        ):
            raise ValueError("invalid country-domain entry")
        if any(
            not isinstance(d, str)
            or not (d == country or (country == "gb" and d == "uk") or IDN.fullmatch(d))
            for d in domains
        ):
            raise ValueError(f"invalid domain for {country}")
        if len(set(domains)) != len(domains):
            raise ValueError(f"duplicate domains for {country}")
    return mapping


def parse_sources(iana: str, icann: str) -> dict[str, list[str]]:
    """Use actual root delegations, not merely approved IDN strings."""
    root = {
        line.strip().lower() for line in iana.splitlines() if not line.startswith("#")
    }
    mapping = {tld: {tld} for tld in root if COUNTRY.fullmatch(tld)}
    if "uk" in root:
        mapping.setdefault("gb", set()).add("uk")
    tables = _Tables()
    tables.feed(icann)
    tables.close()
    for rows in tables.tables:
        columns = None
        for row in rows:
            if "cctld reference" in row and "primary string" in row:
                columns = (
                    row.index("cctld reference"),
                    row.index("primary string"),
                    row.index("desired variant string(s)"),
                )
                continue
            if columns is None or max(columns) >= len(row):
                continue
            country, primary, variants = (row[i] for i in columns)
            if not COUNTRY.fullmatch(country):
                continue
            for label in IDN.findall(primary + " " + variants):
                if label in root:
                    mapping.setdefault(country, set()).add(label)
    result = {
        c: sorted(domains, key=lambda d: (d != c, d)) for c, domains in mapping.items()
    }
    return _validate(result)


def domains_for_countries(
    countries: list[str], mapping: dict[str, list[str]] | None = None
) -> list[str]:
    if mapping is None:
        mapping = {}
    # A country can have no delegated TLD; IP policy still applies.
    return list(
        dict.fromkeys(
            domain for country in countries for domain in mapping.get(country, [])
        )
    )


def refresh_country_domains() -> dict[str, list[str]]:
    """Fetch once per generation, returning data without writing any files."""

    def fetch(url):
        rc, content, error = run_command(
            ["curl", "-fLsS", "--connect-timeout", "5", "--max-time", "15", url],
            timeout=20,
        )
        if rc:
            raise ValueError(error.strip() or f"curl failed for {url}")
        return content

    try:
        mapping = parse_sources(fetch(IANA_URL), fetch(ICANN_URL))
    except (OSError, ValueError, TypeError) as exc:
        die(f"national DNS zone download or parsing failed: {exc}")
    print("OK: loaded national DNS zones")
    return mapping
