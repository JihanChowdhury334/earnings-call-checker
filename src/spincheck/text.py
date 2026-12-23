"""Text normalization shared by filings and transcripts.

Character offsets in claims and citations point into *normalized* text, so normalization
must be deterministic and versioned: changing it would shift every stored offset.
"""

from __future__ import annotations

import re
import unicodedata

from bs4 import BeautifulSoup
from bs4.element import NavigableString

NORMALIZATION_VERSION = "norm-v1"

_SPACES = re.compile("[ \t\u00a0\u2007\u2009\u202f]+")
_BLOCK_TAGS = ["p", "div", "li", "tr", "table", "h1", "h2", "h3", "h4", "h5", "h6"]


def normalize_text(text: str) -> str:
    """NFC unicode, unified line endings, single spaces, at most one blank line in a row.

    Curly quotes and dashes are kept: quotes from transcripts must match verbatim.
    """
    text = unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n")
    lines = [_SPACES.sub(" ", line).strip() for line in text.split("\n")]
    out: list[str] = []
    for line in lines:
        if line or (out and out[-1]):
            out.append(line)
    return "\n".join(out).strip()


def html_to_text(html: str, *, drop_tables: bool = False) -> str:
    """Readable text from an SEC HTML document: one line per block element."""
    soup = BeautifulSoup(html, "lxml")
    for tag in soup.find_all(["script", "style", "head"]):
        tag.decompose()
    if drop_tables:
        for tag in soup.find_all("table"):
            tag.decompose()
    for br in soup.find_all("br"):
        br.replace_with(NavigableString("\n"))
    for td in soup.find_all(["td", "th"]):
        td.append(NavigableString(" "))
    for tag in soup.find_all(_BLOCK_TAGS):
        tag.insert_before(NavigableString("\n"))
        tag.append(NavigableString("\n"))
    text = normalize_text(soup.get_text(""))
    # A bullet character alone on a line belongs to the next line.
    return re.sub(r"(?m)^([•·▪◦])\n(?=\S)", r"\1 ", text)
