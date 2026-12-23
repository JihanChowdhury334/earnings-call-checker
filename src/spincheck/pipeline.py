"""Load everything needed to check one call: official data and the transcript."""

from __future__ import annotations

from spincheck.official import OfficialData
from spincheck.resolve import CallContext
from spincheck.sources.edgar.client import EdgarClient
from spincheck.transcript import Transcript, parse_call_id, transcript_from_cfo_commentary
from spincheck.transcript.store import load_transcript, transcript_path


def load_call(
    client: EdgarClient, call_id: str, data: OfficialData | None = None
) -> tuple[CallContext, Transcript | None]:
    """The call's context, plus its transcript: a saved one from data/transcripts/ if present,
    otherwise NVIDIA-style CFO commentary from the same-day 8-K, otherwise None.

    Pass the same `data` for several calls of one company to parse each filing only once."""
    ticker, period = parse_call_id(call_id)
    assert period.fiscal_quarter is not None
    ctx = CallContext.load(data or OfficialData(client, ticker), period)
    if transcript_path(call_id).exists():
        return ctx, load_transcript(call_id)
    cfo = next((d for d in ctx.same_day if d.doc_type == "EX-99.2"), None)
    if cfo is not None:
        return ctx, transcript_from_cfo_commentary(cfo, period.fiscal_year, period.fiscal_quarter)
    return ctx, None
