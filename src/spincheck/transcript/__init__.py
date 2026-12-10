"""Transcripts: normalized call text with speaker turns and exact character offsets."""

from spincheck.transcript.loaders import parse_plain_transcript, transcript_from_cfo_commentary
from spincheck.transcript.model import (
    SourceKind,
    Transcript,
    TranscriptSource,
    Turn,
    make_call_id,
    parse_call_id,
)

__all__ = [
    "SourceKind",
    "Transcript",
    "TranscriptSource",
    "Turn",
    "make_call_id",
    "parse_call_id",
    "parse_plain_transcript",
    "transcript_from_cfo_commentary",
]
