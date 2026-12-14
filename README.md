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

Version 1 in progress: stages 0–7, 9 and 10 built (stage 7 gold set awaiting human review); stage 8 (LLM extraction) next. Example report: [reports/NVDA-FY2026-Q3-with-synthetic.md](reports/NVDA-FY2026-Q3-with-synthetic.md). See [DESIGN.md](DESIGN.md) for the architecture and roadmap,
[DECISIONS.md](DECISIONS.md) for the reasoning behind each design choice, and
[FAILURES.md](FAILURES.md) for failure cases found so far.

## Setup

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
cp .env.example .env   # then fill in SEC_USER_AGENT and LLM_API_KEY
```

## Usage

```bash
uv run spincheck calendar NVDA                 # fiscal quarters as calendar dates
uv run spincheck release NVDA FY2026-Q3        # every number in the earnings release, cited
uv run spincheck release NVDA FY2026-Q3 --doc EX-99.2   # NVIDIA's CFO commentary
uv run spincheck guidance NVDA                 # guidance vs. actual, as a Markdown table
uv run spincheck transcript NVDA-FY2026-Q3     # load a call transcript (default: CFO commentary)
uv run spincheck transcript NVDA-FY2026-Q3 --file data/raw/nvda_q3fy26.txt
uv run spincheck gold-review eval/gold/NVDA-FY2026-Q3.jsonl  # gold set -> Markdown review sheet
uv run spincheck eval-resolver eval/gold/*.jsonl    # score the resolver on gold claims
uv run spincheck report NVDA-FY2026-Q3 --claims eval/gold/NVDA-FY2026-Q3.jsonl  # post-call report
```

Add `--offline` to use only cached SEC data.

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
