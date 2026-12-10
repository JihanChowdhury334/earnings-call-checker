"""Save and load normalized transcripts under data/transcripts/ (gitignored, D-007)."""

from __future__ import annotations

from pathlib import Path

from spincheck.transcript.model import Transcript

DEFAULT_DIR = Path("data/transcripts")


def transcript_path(call_id: str, root: Path = DEFAULT_DIR) -> Path:
    return root / f"{call_id}.json"


def save_transcript(t: Transcript, root: Path = DEFAULT_DIR) -> Path:
    path = transcript_path(t.call_id, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(t.model_dump_json(indent=2), encoding="utf-8")
    return path


def load_transcript(call_id: str, root: Path = DEFAULT_DIR) -> Transcript:
    return Transcript.model_validate_json(
        transcript_path(call_id, root).read_text(encoding="utf-8")
    )
