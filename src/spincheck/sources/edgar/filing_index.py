"""Parse a filing's index page to find its documents (e.g. the EX-99.1 press release)."""

from __future__ import annotations

from dataclasses import dataclass

from bs4 import BeautifulSoup

from spincheck.sources.edgar.client import EdgarClient
from spincheck.sources.edgar.submissions import Filing


@dataclass(frozen=True)
class FilingDocument:
    sequence: str
    description: str
    filename: str
    doc_type: str  # e.g. "8-K", "EX-99.1", "EX-99.2", "GRAPHIC"


def parse_filing_index(html: str) -> list[FilingDocument]:
    soup = BeautifulSoup(html, "lxml")
    docs: list[FilingDocument] = []
    for table in soup.find_all("table", class_="tableFile"):
        for row in table.find_all("tr"):
            cells = row.find_all("td")
            if len(cells) < 4:
                continue
            link = cells[2].find("a")
            filename = link.get_text(strip=True) if link else cells[2].get_text(strip=True)
            filename = filename.split()[0] if filename else ""
            if not filename:
                continue
            docs.append(
                FilingDocument(
                    sequence=cells[0].get_text(strip=True),
                    description=cells[1].get_text(" ", strip=True),
                    filename=filename,
                    doc_type=cells[3].get_text(strip=True),
                )
            )
    return docs


def list_documents(client: EdgarClient, filing: Filing) -> list[FilingDocument]:
    return parse_filing_index(client.get_text(filing.index_url))


def find_exhibit(docs: list[FilingDocument], doc_type: str) -> FilingDocument | None:
    """First document of a type, e.g. 'EX-99.1'. Matching ignores case."""
    for d in docs:
        if d.doc_type.upper() == doc_type.upper():
            return d
    return None
