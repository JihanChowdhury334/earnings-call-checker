# SpinCheck

An earnings-call fact-checker. SpinCheck reads an earnings call transcript, extracts the
checkable claims executives make, and verifies them against official numbers:

- the same-day earnings press release (SEC Form 8-K, Exhibit 99.1),
- SEC XBRL financial data from the EDGAR API,
- what the company guided on previous calls.

It flags spin as well as wrong numbers: generous rounding, cherry-picked comparisons,
gaps between adjusted (non-GAAP) and official (GAAP) figures, and quiet guidance cuts.
Every flag cites the exact filing, table, and line it was checked against.

SpinCheck does not predict stock prices or give buy/sell signals. It only checks claims.

## Status

Version 1 in progress: stages 0–1 of 10 complete. See [DESIGN.md](DESIGN.md) for the architecture and roadmap,
[DECISIONS.md](DECISIONS.md) for the reasoning behind each design choice, and
[FAILURES.md](FAILURES.md) for failure cases found so far.

## Setup

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
cp .env.example .env   # then fill in SEC_USER_AGENT and LLM_API_KEY
```

## Development

```bash
uv run ruff check .        # lint
uv run ruff format .       # format
uv run mypy                # type check (strict)
uv run pytest              # tests
```

Tests marked `network` hit live services and are skipped in CI:
`uv run pytest -m network` runs them locally.

## Data policy

Downloaded filings, third-party transcripts, and audio live in `data/`, which is never
committed. The evaluation set in `eval/gold/` stores only short quotes and character
offsets from transcripts.
