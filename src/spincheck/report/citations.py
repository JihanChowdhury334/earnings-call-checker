"""Check that a citation points at a real place in a real filing.

A table citation must name a table, row and column that exist in that document; a text
citation's quote must sit at its exact offsets; an XBRL citation must name a fact that the
cited filing reported. This is the stage 10 "every citation resolves" check.
"""

from __future__ import annotations

from spincheck.resolve.context import CallContext
from spincheck.schema import Citation
from spincheck.schema.verdict import TableLocator, TextLocator, XbrlLocator


def citation_resolves(c: Citation, ctx: CallContext) -> bool:
    loc = c.locator
    if isinstance(loc, XbrlLocator):
        if ctx.xbrl is None:
            return False
        return ctx.xbrl.facts.contains(
            loc.concept, loc.unit, loc.period_start, loc.period_end, c.accession_number
        )
    doc = next((d for d in ctx.documents if d.url == c.document_url), None)
    if doc is None or doc.filing.accession != c.accession_number:
        return False
    if isinstance(loc, TextLocator):
        return doc.text[loc.char_start : loc.char_end] == loc.quote
    assert isinstance(loc, TableLocator)
    return any(
        t.title == loc.table_title
        and any(
            v.row_label == loc.row_label and v.column_label == loc.column_label for v in t.values
        )
        for t in doc.tables
    )
