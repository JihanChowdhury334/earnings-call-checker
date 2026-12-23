# SpinCheck design

## 1. What it is

SpinCheck checks what executives say on earnings calls against what the company officially
reported. It takes a transcript (later, audio), extracts each checkable claim, looks up the
official number, and produces a report that labels each claim and cites its source.

### Goals

1. Extract checkable financial claims from earnings-call transcripts into a structured form.
2. Verify each claim against official sources, with deterministic code.
3. Flag spin as well as errors:
   - **Rounding up**: "nearly 2 points" when the change was 1.4.
   - **Cherry-picked comparison**: quoting quarter-over-quarter growth when year-over-year is down.
   - **Non-GAAP gap**: an adjusted number presented without, or far from, the official number.
   - **Quiet guidance cut**: a forecast lower than the last one, without saying so.
4. Cite the exact source of every flag: filing, document, table/XBRL fact, row, column.
5. Produce data (claims, labels, eval results) that V2 can train and benchmark on.

### Non-goals

- No stock-price prediction, no buy/sell/hold signals, no sentiment scores.
- No judgment on qualitative strategy claims ("our moat is widening"). These are labeled
  `not_checkable`.

### Requirements

| Area | Requirement |
|---|---|
| Language | Python 3.12+, fully typed (`mypy --strict`), tested with pytest |
| CI | GitHub Actions: lint, format, typecheck, tests. CI never touches the network. |
| SEC access | User-Agent with name + contact email; at most 10 requests/second (we default to 5); cache every response locally |
| Citations | Every verdict that asserts something (verified, misleading, false) and every flag cites at least one source. Enforced in the schema. |
| Secrets | Only in `.env` (gitignored). `.env.example` documents every variable. |
| Data | Third-party transcripts and downloaded filings stay in `data/` (gitignored) |

## 2. Finance background

- **SEC / EDGAR**: the US securities regulator and its public filing database.
- **8-K**: a filing for material events. On earnings day it carries the press release
  (Exhibit 99.1). NVIDIA also files a CFO Commentary (Exhibit 99.2).
- **10-Q / 10-K**: quarterly and annual reports, filed days or weeks after the call. The 10-K
  covers the full year and usually does not report the fourth quarter separately.
- **XBRL**: machine-readable tags on the numbers in 10-Q/10-K filings (concept, period, unit,
  and optional *dimensions* such as segment).
- **GAAP / non-GAAP**: official accounting rules vs. company-adjusted figures. Companies must
  publish a reconciliation between them.
- **Guidance / outlook**: management's forecast for the next period, often a midpoint
  plus or minus a percentage.
- **Fiscal year**: the company's accounting year. NVIDIA's ends in late January, Microsoft's
  on June 30, Apple's on the last Saturday of September (some years have 53 weeks).
- **YoY / QoQ**: year-over-year and quarter-over-quarter ("sequential") comparisons.
- **Segment**: a business unit the company reports separately. NVIDIA's market platforms
  (Data Center, Gaming, ...) are disclosed in the press release, and differ from its two
  formal reporting segments (Compute & Networking, Graphics).

## 3. Architecture

```
            ┌──────────────────────── official data (deterministic) ───────────────────────┐
            │  EDGAR client ─► XBRL facts ─┐                                                │
            │  (UA, rate     ─► 8-K press   ├─► Fact store ◄── fiscal calendar               │
            │   limit, cache)   release ────┤                                                │
            │               ─► guidance hist┘                                                │
            └───────────────────────────────────────┬──────────────────────────────────────┘
                                                    │ lookup
 transcript ─► speaker turns ─► LLM extractor ─► Claims ─► resolver + spin rules ─► Verdicts ─► report
 (audio ─► ASR, stretch)        (LLMClient         │       (plain Python)            (cited)
                                 interface)        │
                                                   └──────────────► eval harness ◄── gold set
```

**The core principle: AI extracts, code resolves.** The language model only turns speech into
a `Claim`: what metric, what period, what number, what comparison, which hedge words. It
never sees or produces the official value. Resolution is plain Python that looks up facts
and applies written-down rules. This gives us:

- Correctness we can test: every rule has unit tests.
- Diagnosable errors: a wrong flag is either an extraction error or a resolution error,
  never a mix.
- A training target for V2: the model's whole job fits in one JSON schema.

### Components (in `src/spincheck/`)

| Module | Responsibility |
|---|---|
| `schema/` | `Claim`, `Verdict`, `Citation`, `FiscalPeriod`: the shared contract |
| `config.py` | Settings from environment / `.env` |
| `calendar/` | Map (company, fiscal year, quarter) ↔ calendar dates |
| `sources/edgar/` | HTTP client: User-Agent, rate limiter, disk cache, retries |
| `sources/xbrl.py` | XBRL → normalized facts; derives Q4; handles restatements |
| `sources/press_release.py` | Parse 8-K Ex. 99.1 tables: GAAP, non-GAAP reconciliation, outlook |
| `sources/guidance.py` | Guidance history: past outlooks vs actuals |
| `transcript/` | Load transcripts into speaker turns with character offsets |
| `extract/` | Rules extractor, LLM extractor with its `LLMClient` interface and versioned prompt, and the grounding check both pass through |
| `resolve/` | What was public at call time (`context`), official-number lookup (`lookup`), precision-aware number matching (`numbers`), verdicts and the four spin rules (`resolver`) |
| `report/` | Markdown report (`markdown`), interactive page (`html`), citation check (`citations`) |
| `evaluation/` | Gold-set scoring, and the label-free pipeline evaluation (`pipeline`) |
| `sample.py` | Offline mode on the filings in `tests/fixtures` |
| `asr/` | Speech-to-text (stretch goal for V1) |

## 4. Data sources

| Source | What it gives | When available | Access |
|---|---|---|---|
| EDGAR submissions API (`data.sec.gov/submissions/CIK##########.json`) | Filing index per company | Live | Free, UA required |
| EDGAR companyfacts API (`data.sec.gov/api/xbrl/companyfacts/...`) | Every XBRL fact a company has reported, **without dimensions** (no segments) | After 10-Q/10-K | Free, UA required |
| Filing XBRL instance documents | All facts *with* dimensions (segments) | After 10-Q/10-K | Free, UA required |
| 8-K Exhibit 99.1 (press release) | Same-day headline numbers, non-GAAP reconciliation, outlook | Call day | Free, UA required |
| 8-K Exhibit 99.2 (NVIDIA CFO Commentary) | Official text of prepared remarks | Call day | Free, UA required |
| Earnings call transcripts | What was said, including Q&A | Call day | See transcript policy |

### Transcript policy

- Third-party transcripts (e.g. from financial news sites) are copyrighted. They are only
  stored in `data/transcripts/`, which is gitignored.
- The gold eval set commits only short quotes and character offsets, not full transcripts.
- Where possible, use NVIDIA's CFO Commentary (a public SEC filing) for prepared remarks.
- **Any public-facing demo uses our own Whisper transcription of the company's webcast
  audio**, not a third-party transcript.

## 5. Claim schema

Defined in `src/spincheck/schema/claim.py`. Summary:

| Field | Meaning |
|---|---|
| `claim_id`, `call_id` | IDs, e.g. `NVDA-FY2026-Q3` |
| `speaker` | name + role |
| `source_span` | exact `quote` + `char_start`/`char_end` in the transcript; `timestamp_s` later |
| `section` | `prepared_remarks` or `qa` |
| `claim_type` | `actual`, `guidance`, or `qualitative` |
| `metric` / `metric_raw` | canonical metric enum, and the phrase as spoken |
| `segment` | company-specific segment, or null for the whole company |
| `basis` | `gaap`, `non_gaap`, or `unspecified` |
| `period` / `period_raw` | fiscal year + quarter + span, and the phrase as spoken |
| `value` | `kind` (level / change_pct / change_abs / change_pp), `number`, `unit`, `scale` |
| `comparison` | `yoy`, `qoq`, `vs_guidance`, `vs_record`, ... and baseline period |
| `guidance_range` | low / high for guidance claims |
| `hedge_words` / `approximation` | "nearly", "over"... and the resulting bound type |
| `extraction_meta` | provider, model, prompt version, schema version |

The `Verdict` (`schema/verdict.py`) carries `status`, `flags`, `official_value`,
`rule_ids`, `explanation`, and `citations`. A `Citation` points at one place in one filing:
an XBRL fact (concept, period, dimensions), a table cell (table, row, column), or a text span.

## 6. V1 pipeline stages

| # | Stage | Done when |
|---|---|---|
| 0 | Scaffold: repo, CI, docs, schema | CI green: ruff, `mypy --strict`, pytest |
| 1 | EDGAR client | A second fetch makes zero network calls; limiter test passes; refuses to run without a valid User-Agent |
| 2 | Fiscal calendar | Tests pass for NVIDIA, Apple (53-week year), Microsoft, AMD, based on filing metadata |
| 3 | XBRL facts | NVIDIA quarterly revenue, gross margin, EPS for 8 quarters match hand-checked filings, Q4 derived |
| 4 | Press release parser | Every number in NVIDIA's Q3 FY2026 release tables parsed with cell-level citations, including market-platform revenue |
| 5 | Guidance history | 8-quarter NVIDIA guidance-vs-actual table, hand-checked |
| 6 | Transcript ingest | Test call loads as speaker turns; every turn maps to exact characters |
| 7 | Gold eval set | 40–60 hand-checked claims with verdicts, covering every spin type |
| 8 | Claim extraction | 100% of quotes are exact substrings; claim precision/recall and field accuracy reported |
| 9 | Resolution + spin rules | Every rule unit-tested; verdict accuracy reported on gold set |
| 10 | Report | End-to-end report for the test call; every citation resolves to a real filing location |
| 11 | Audio (stretch) | Pipeline runs from audio; word error rate measured and logged |

**V1 is done when stages 0–10 pass on transcripts.** Stage 11 is a stretch goal.

**Progress**: Stages 0–6 done (2026-12-10). Stage 7 (gold set) drafted: 47 real claims from the NVDA Q3 FY26 CFO Commentary plus 7 synthetic spin cases (`eval/gold/`), review sheets in `eval/review/`; waiting on hand review and a full call transcript for Q&A claims. Stage 9 (resolver + spin rules) done (2026-12-12): 54/54 gold claims resolve to their labels (an upper bound, see D-046). Stage 10 (report) done (2026-12-14) on gold claims: `reports/`, every citation checked (83/83 resolve). Stage 8 (extraction) built (2026-12-23): the rules extractor is scored on 12 quarters, 4 of them unseen (README); the LLM extractor is built and tested against a fake endpoint, and a live score waits on an API key.

### First test case

NVIDIA, fiscal 2026 Q3 (quarter ended late October 2025). Chosen because the fiscal year
doesn't match the calendar year, the 10-Q and later filings exist (so restatements are
visible), it has a prior-quarter outlook to check, and NVIDIA's CFO Commentary is public.

## 7. Evaluation

The eval harness (`eval/`) compares pipeline output to a hand-checked gold set.

- **Gold set** (`eval/gold/*.jsonl`): one record per claim, holding the `Claim` and the
  correct `Verdict` in the production schema. Built before the extractor exists, so it can't
  be shaped by the extractor's output.
- **Review sheet**: for hand-checking, each gold claim is rendered as a Markdown table
  with the quote, the proposed fields and verdict, and a direct EDGAR link with the table, row,
  and column to look at. Corrections go back into the JSONL, which stays the source of truth.
- **Metrics**
  - Claim detection: precision (share of extracted claims that are real), recall (share of
    real claims that were extracted), F1 (their harmonic mean).
  - Field accuracy: per-field exact match (metric, period, basis, value, comparison, ...).
  - Verdict accuracy: status and flags vs gold, with a confusion matrix.
  - Citation validity: share of citations that resolve to a real filing location.
- Results are saved to `eval/results/` as JSON with the model, prompt version, and git commit,
  so V2 models are scored by the same code.

## 8. Roadmap

- **V1 (now, target late January 2027)**: recorded calls / transcripts; hosted open-weight
  LLM behind `LLMClient`; stages 0–10 above.
- **V2 (later, local AMD RX 9060 XT 16 GB, ROCm)**: fine-tune small models (0.5B–3B) with
  LoRA on claim data produced by V1; reinforcement learning with a fact-check reward (the
  deterministic resolver scores extractions); a model sizing study; quantization; benchmarks
  against frontier models with the V1 eval harness.
- **V3 (later)**: live streaming with Whisper and the V2 model sharing one GPU, plus a live
  dashboard. `SourceSpan.timestamp_s` is already in the schema for this.

### How V1 prepares for V2/V3

- The `Claim` JSON schema is the training target and the structured-output format.
- Gold and pipeline records pair transcript spans with claims: that pairing is a ready-made
  supervised fine-tuning example.
- The resolver is deterministic, so it can act as the reward function for RL.
- `LLMClient` is an interface; a local model is just another provider.
