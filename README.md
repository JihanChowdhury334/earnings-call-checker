# SpinCheck

SpinCheck checks what executives say about their earnings against what the company filed with
the SEC. It finds each claim, looks up the official number, and labels the claim with a link to
the exact table, row and column it was checked against.

It catches wrong numbers and four kinds of spin: generous rounding, one-sided comparisons,
adjusted figures passed off as official ones, and lowered forecasts nobody mentioned.

![A quarter of NVIDIA's CFO commentary with checked sentences highlighted](docs/screenshot.png)

## Try it

You need [uv](https://docs.astral.sh/uv/). No API key or setup: `--sample` uses real NVIDIA
filings stored in this repository.

```bash
git clone https://github.com/JihanChowdhury334/earnings-call-checker
cd earnings-call-checker
uv run spincheck --sample check "Operating expenses were \$4.2 billion."
```

```
MISLEADING [non_gaap_gap]  Operating expenses
  The number said matches the non-GAAP figure $4,215M, but it wasn't labeled non-GAAP; the
  official GAAP figure is $5,839M.
```

Then open `docs/index.html` in a browser for the interactive report on 11 quarters.

## How it works

```
transcript -> extractor -> grounding -> resolver -> verdict with SEC citations
              (rules        (quote and    (plain Python: official number,
               or LLM)       number must   precision, four spin rules)
                             be in the text)
```

**AI may extract; only code judges.** An extractor copies what was said into a small schema that
has no field for the official number, so a model can't decide whether a claim is true. Before a
claim is used, code checks that its quote is in the transcript word for word and that its number
is in the quote. The resolver then uses only filings that were public on the day of the call.

There are two extractors behind one interface. The **rules** extractor needs no key and
produced every result below. The **LLM** extractor (`--extractor llm`) works with any
OpenAI-compatible API. It is tested against a fake endpoint and **has not been scored on a live
model yet**.

## Results

Measured on 12 quarters of NVIDIA CFO commentary (SEC Form 8-K, Exhibit 99.2). The rules were
written using the first 8 quarters, then frozen before running on the last 4.

| | First 8 quarters | Last 4, unseen |
|---|---|---|
| Claims checked | 444 | 158 |
| Verified / couldn't verify / flagged | 370 / 69 / 5 | 144 / 10 / 4 |
| False alarms on numbers | 0 | 0 |
| Dollar and percent figures captured | 358 of 475 (75%) | 120 of 196 (61%) |
| Planted errors caught | 616 of 635 (97%) | 204 of 214 (95%) |

- **False alarms**: these filings are reviewed before release, so a "false" or "rounded up"
  verdict on one would almost surely be SpinCheck's mistake.
- **Planted errors**: one number or direction in the text is changed and the whole pipeline runs
  again. Unseen quarters: 107 of 109 wrong numbers, 40 of 40 flipped directions, and 57 of 65
  one-digit roundings were caught. The misses are mostly cases where the filing prints too few
  digits to tell.
- **The flags**: in 5 of the 12 quarters NVIDIA's gross-margin forecast was below its previous
  one and the commentary didn't say so. It may have been explained on the call.

Reproduce with `uv run spincheck eval-pipeline`. Raw output: [eval/results/pipeline-rules.json](eval/results/pipeline-rules.json).

### Limits

- One company, and written commentary, not live speech. Unscripted Q&A will be harder.
- The unseen quarters include segments NVIDIA introduced in 2026, such as Edge Computing. The
  frozen rules miss them, which is much of the drop from 75% to 61%.
- After the freeze, one resolver crash on the unseen quarters was fixed (F-019). The extractor
  was not changed.
- The 54 hand-labeled claims in `eval/gold/` are drafts awaiting human review, so no accuracy
  figure here relies on them.

## Use it on live SEC data

```bash
cp .env.example .env     # set SEC_USER_AGENT (SEC asks for a name and email)
uv run spincheck guidance NVDA                    # forecasts vs. results
uv run spincheck report NVDA-FY2026-Q3            # full report as Markdown
uv run spincheck transcript NVDA-FY2026-Q3 --file call.txt   # use your own transcript
```

`uv run spincheck --help` lists every command.

## Development

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest -m "not network"
```

CI runs these offline on Python 3.12 and 3.13, including an end-to-end gate: the build fails if
the pipeline raises a false alarm on any of the 12 quarters.

- [DESIGN.md](DESIGN.md): architecture and roadmap
- [DECISIONS.md](DECISIONS.md): each design choice and its tradeoffs
- [FAILURES.md](FAILURES.md): what went wrong and how it was handled

Downloaded filings and third-party transcripts stay in `data/`, which is never committed.
SpinCheck does not predict stock prices or give investment advice.
