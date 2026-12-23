# Decision log

Every design choice, why it was made, what else was considered, and what it costs.
Newest at the bottom. Superseded decisions are kept and marked, not deleted.

Format: **Decision**, **Why**, **Alternatives**, **Tradeoffs**.

---

## D-001: AI extracts, deterministic code resolves
*2026-12-09, Stage 0*

- **Decision**: The LLM only converts speech into a structured `Claim`. Looking up official
  numbers and judging the claim is plain Python.
- **Why**: LLMs are good at reading messy language and unreliable with arithmetic and facts.
  Splitting the two makes every verdict reproducible and testable, and every error traceable
  to one side. It also gives V2 a narrow, well-defined training task.
- **Alternatives**: Ask an LLM "is this claim true?" with the filing in context (simpler,
  but unauditable and non-deterministic). Retrieval-augmented generation (RAG), where the
  model reads retrieved filing passages and answers (still lets the model state the number).
- **Tradeoffs**: Rules must be written by hand for every spin type, and claims the schema
  can't express are missed. We accept lower coverage for trustworthy output.

## D-002: Tooling: Python 3.12+, uv, ruff, mypy --strict, pytest, Pydantic v2
*2026-12-09, Stage 0*

- **Decision**: uv for environments and a committed lockfile; ruff for lint + format; strict
  mypy; Pydantic v2 for all data models; CI on Python 3.12 and 3.13.
- **Why**: uv is fast and produces reproducible installs (`uv.lock`). Strict typing catches
  unit/field mix-ups early. Pydantic validates data at runtime *and* exports JSON Schema,
  which we send to the LLM as the required output format.
- **Alternatives**: pip + requirements.txt (no lockfile by default); Poetry (slower);
  dataclasses (no runtime validation, no JSON Schema export).
- **Tradeoffs**: Strict mypy is slower to write against. uv is newer than pip.

## D-003: One schema package is the contract; models are strict and frozen
*2026-12-09, Stage 0*

- **Decision**: `spincheck.schema` holds `Claim`, `Verdict`, `Citation`, `FiscalPeriod`.
  All models reject unknown fields and are immutable. Closed sets are enums.
- **Why**: Extraction, resolution, eval, and V2 training all read and write the same
  objects. Rejecting unknown fields means an LLM can't sneak in an `official_value`. Enums
  turn accuracy into exact matching, and give a small model a fixed vocabulary to learn.
- **Alternatives**: Free-text metric names (more flexible, impossible to score reliably).
- **Tradeoffs**: Adding a metric means a schema change. A `schema_version` field and the
  `OTHER` metric soften this.

## D-004: Spoken number and scale stored separately
*2026-12-09, Stage 0*

- **Decision**: `ClaimValue` stores `number=51.2, scale=billion`, not `51200000000`.
  Code computes `base_value`.
- **Why**: The model copies what was said instead of doing multiplication, which is where
  models (especially small V2 models) make silly errors.
- **Alternatives**: Base units only (one field, but asks the model to do arithmetic).
- **Tradeoffs**: One extra field to get right.

## D-005: Segment is a free string for now
*2026-12-09, Stage 0*

- **Decision**: `Claim.segment` is a string (or null for the whole company), to be validated
  against a per-company list in `config/companies.yaml` from Stage 2.
- **Why**: Segments differ by company (NVIDIA's "Data Center", Apple's "Services").
  A single global enum would be large and constantly changing.
- **Alternatives**: Global enum (strict but brittle).
- **Tradeoffs**: Validation happens outside the schema, in company config.

## D-006: Open-weight model with a permissive license, served via OpenRouter
*2026-12-09, Stage 0*

- **Decision**: Claim extraction uses an open-weight model accessed through OpenRouter's
  OpenAI-compatible API, behind our own `LLMClient` interface. Default model:
  **Qwen3-235B-A22B-Instruct-2507** (`qwen/qwen3-235b-a22b-2507`), licensed Apache 2.0.
  Set in `.env` as `LLM_MODEL`, so it can change without code changes.
- **Why**:
  - V1 outputs become V2 training data. Some commercial API terms restrict using outputs to
    train competing models. An Apache-2.0 model's outputs carry no such restriction.
  - Llama models were considered but not chosen: the Llama 3.x community license adds
    conditions on models trained with Llama outputs (naming and attribution). Apache 2.0
    does not.
  - Qwen3-235B-A22B-Instruct-2507 supports JSON-schema structured output on OpenRouter, and
    its non-"thinking" instruct variant is faster and cheaper for extraction.
  - Qwen also publishes small models (under 1B to 4B), so the V2 student and the V1 teacher
    can share a family and a chat format.
  - OpenRouter gives one key for many models and hosts, so swapping models for a
    benchmark is a config change.
- **Alternatives**: Together AI directly (fine, fewer models); a frontier closed model
  (likely more accurate, but output-use restrictions); newer Qwen releases such as Qwen3.8
  27B (candidates to benchmark once their license is confirmed on the model card).
- **Tradeoffs**: Possibly lower extraction accuracy than frontier models; that gap is
  measured by the eval harness rather than assumed. OpenRouter adds a middle layer whose
  hosting providers vary: we will request only providers that support structured output and
  don't store or train on prompts (OpenRouter's provider routing preferences). We avoid
  `:free` model variants, whose hosts may log prompts.

## D-007: Transcript policy
*2026-12-09, Stage 0*

- **Decision**: Third-party transcripts are stored only in gitignored `data/`. The committed
  gold set holds only short quotes and offsets. NVIDIA's CFO Commentary (a public SEC filing)
  is used for prepared remarks where possible. Public demos use our own Whisper
  transcription of webcast audio.
- **Why**: Transcripts from news sites are copyrighted; SEC filings and our own transcriptions
  are not a licensing problem.
- **Tradeoffs**: Others can't reproduce the eval without getting the transcripts themselves.
  Offsets are tied to one transcript version, so the loader must normalize text consistently.

## D-008: Citations are required by the schema, not by convention
*2026-12-09, Stage 0*

- **Decision**: A `Verdict` with status verified / misleading / false, or with any flag, fails
  validation without at least one `Citation`. `misleading` requires at least one flag.
- **Why**: "Every flag must cite its exact source" is a core requirement. Enforcing it in
  the data model makes it impossible to forget in any code path.
- **Tradeoffs**: Resolver code must always build citations, even in quick experiments.

## D-009: "Unspecified" accounting basis is a first-class value
*2026-12-09, Stage 0*

- **Decision**: `Basis` has `gaap`, `non_gaap`, and `unspecified`. For unspecified claims,
  the resolver checks both and flags a non-GAAP gap if only the adjusted number fits.
- **Why**: Executives often say "gross margin was 73.5%" without saying it's non-GAAP. Forcing
  the model to guess would hide exactly the spin we want to catch.

## D-010: First test case is NVIDIA fiscal 2026 Q3
*2026-12-09, Stage 0*

- **Decision**: Build the pipeline end to end on NVIDIA's Q3 FY2026 call first.
- **Why**: Non-calendar fiscal year from day one; all follow-up filings exist; a prior outlook
  to test guidance checks; CFO Commentary on EDGAR.
- **Alternatives**: AMD (simpler calendar, so less coverage); the latest quarter (follow-up
  10-Q may not be filed yet).
- **Tradeoffs**: An unusually strong quarter may have few false claims, so the gold set may
  need examples from other quarters to cover every spin type.

## D-011: SEC rate limit defaults to 5 requests/second, hard cap 10
*2026-12-09, Stage 0*

- **Decision**: `SEC_MAX_REQUESTS_PER_SECOND` defaults to 5; config rejects anything above 10.
  A User-Agent with a name and an email is required to start.
- **Why**: SEC's fair-access policy publishes 10 req/s as the ceiling and can block clients
  that exceed it. Half the limit leaves headroom; with caching, speed barely matters.

## D-012: CI never touches the network
*2026-12-09, Stage 0*

- **Decision**: Tests that need SEC or an LLM are marked `network` and skipped in CI. Unit
  tests use small saved responses in `tests/fixtures/`.
- **Why**: CI must be fast, deterministic, and need no secrets.
- **Tradeoffs**: Fixtures can drift from the live API; network tests are run locally before
  each stage is marked done.

## D-013: Gold eval set before the extractor; audio is a stretch goal
*2026-12-09, Stage 0*

- **Decision**: The hand-checked gold set (Stage 7) is built before claim extraction
  (Stage 8). Audio transcription (Stage 11) is a V1 stretch goal; V1 is done at Stage 10.
- **Why**: A gold set built after seeing extractor output tends to match the extractor's
  mistakes. Audio adds a second error source (transcription) that would muddy V1's
  measurements.

## D-014: One EDGAR client is the only code that talks to SEC
*2026-12-09, Stage 1*

- **Decision**: All SEC traffic goes through `EdgarClient`, which refuses non-SEC hosts and
  non-HTTPS URLs, and refuses to start without a User-Agent containing a name and email.
- **Why**: Rate limits and caching only work if nothing bypasses them. One choke point also
  makes testing easy: swap the network for a fake and every caller is covered.
- **Alternatives**: Third-party EDGAR libraries (e.g. `edgartools`, `sec-edgar-downloader`).
  Useful, but they hide the rate-limit and cache behavior we need to explain and control.
- **Tradeoffs**: We write and maintain ~150 lines ourselves.

## D-015: Rate limiting by spacing, not bursts
*2026-12-09, Stage 1*

- **Decision**: Request starts are spaced at least `1 / rate` seconds apart (0.2 s at 5/s).
- **Why**: A "5 per second" bucket that allows bursts can still put 10 requests in one
  rolling second across a boundary. Spacing guarantees we stay under SEC's limit in every
  window. With caching, we make few requests anyway, so the lost speed doesn't matter.
- **Alternatives**: Token bucket (allows bursts); fixed one-second windows (edge bursts).

## D-016: Cache rules: filed documents forever, API summaries for 24 hours
*2026-12-09, Stage 1*

- **Decision**: URLs under `/Archives/edgar/data/` (filed documents) are cached forever.
  Everything else (submissions, companyfacts) is refetched after 24 hours (`ttl`).
  An `offline` mode never touches the network and serves whatever is cached, however old.
- **Why**: A filed document never changes after it is accepted; a new version is a new
  filing with a new accession number. The API summaries do change when new filings arrive.
  Offline mode makes eval runs reproducible: same cache, same inputs, same results.
- **Alternatives**: HTTP conditional requests (ETag / If-Modified-Since): saves bandwidth
  but still costs a request against the rate limit; can be added later.
- **Tradeoffs**: Within 24 hours, a just-filed 10-Q may not appear in a cached submissions
  index. Set a shorter `ttl` on earnings day.

## D-017: Cache files named by URL hash
*2026-12-09, Stage 1*

- **Decision**: Each response is stored as `<cache>/<host>/<hash[:2]>/<sha256(url)>.body`
  plus a `.meta.json` file recording the URL, fetch time, and content type. Writes are atomic
  (write to a temp file, then rename).
- **Why**: Mirroring URL paths as folders breaks when one URL is a prefix of another (a
  filing folder vs. a file inside it) and needs escaping for query strings. Hashes are always
  valid filenames. Atomic writes mean a crash can't leave a half-written file that looks valid.
- **Tradeoffs**: The cache isn't browsable by eye; the `.meta.json` files say what each is.

## D-018: Retry policy
*2026-12-09, Stage 1*

- **Decision**: Retry on 429, 500, 502, 503, 504 and dropped connections, up to 4 attempts,
  waiting 1 s, 2 s, 4 s (or the server's numeric `Retry-After`, capped at 60 s). Never retry
  403 or 404. Errors are never cached.
- **Why**: Those statuses are temporary by nature. SEC returns 403 for a bad User-Agent or
  after abuse, so retrying would make it worse; the error message says what to check.

## D-019: Fiscal calendars come from filed period-end dates; the rule only projects
*2026-12-10, Stage 2*

- **Decision**: Each 10-K's period end is a fiscal year end; each 10-Q's is the end of Q1, Q2
  or Q3 (decided by its distance from the previous year end, in ~13-week steps). Quarter
  starts are the previous quarter's end + 1 day. A config rule (e.g. "last Sunday of
  January") is used only for quarters not yet filed, and is tested against every filed year.
- **Why**: The filings are the ground truth. SEC's own `fiscalYearEnd` field is only
  approximate (see F-001), and 53-week years put the extra week in different quarters at
  different companies (Apple: Q1; NVIDIA, AMD: Q4), which a simple rule can't know.
- **Alternatives**: Rule-only calendar (wrong in 53-week years); hard-coded date tables
  (no way to keep up to date).
- **Tradeoffs**: Needs the submissions API to build a calendar. Projected quarters are marked
  `source="projected"` so later stages can treat them with care.

## D-020: Fiscal years are named by the calendar year they end in
*2026-12-10, Stage 2*

- **Decision**: The fiscal year ending 2026-01-25 is NVIDIA's "fiscal 2026"; Apple's year
  ending 2025-09-27 is "fiscal 2025".
- **Why**: All four companies name their years this way in their own releases, so claims like
  "third quarter of fiscal 2026" map directly.
- **Tradeoffs**: A company whose year ends in the first days of January may name it after
  the previous year. Not true of our four; would need a per-company setting if added.

## D-021: Company settings live in config/companies.yaml
*2026-12-10, Stage 2*

- **Decision**: Ticker, CIK, fiscal calendar rule, CFO name, and segment row labels per
  company, validated by Pydantic on load.
- **Why**: Adding a company should be a config change, not a code change, and the file
  documents what we know about each company in one place.

## D-022: Compare against the latest value filed on or before the call date
*2026-12-10, Stage 3*

- **Decision**: `XbrlFinancials(as_of=call_date, policy="latest")` by default: among all
  filed versions of a number, use the most recent one filed on or before the call.
- **Why**: Executives quote prior periods the way the company reports them *at that time*:
  after NVIDIA's June 2024 10-for-1 stock split, the year-ago EPS of $2.48 became $0.25 in
  every later filing (F-004). Using "as of the call" means we never judge a claim against
  information that didn't exist yet, and we do use split-adjusted comparisons.
- **Alternatives**: Always the original value (wrong after splits); always the newest value
  (could penalize executives for later restatements).
- **Tradeoffs**: On call day the 10-Q is often not filed yet (NVIDIA files same day; Apple,
  Microsoft and AMD file days later). For the current quarter, the press release (stage 4) is
  the primary source; XBRL covers comparison periods and is the cross-check.

## D-023: Derive missing quarters only for additive metrics
*2026-12-10, Stage 3*

- **Decision**: If a quarter isn't reported directly, derive it by subtraction: Q4 = full
  year − nine months (from the 10-K and Q3 10-Q); other quarters = YTD − previous YTD (cash
  flow statements are year-to-date only). Only for sums like revenue or cash flow, never for
  EPS or rates. Ratios (gross margin) are computed from their parts.
- **Why**: 10-Ks don't report Q4 on its own, and executives talk about Q4 every year.
  EPS isn't additive because the share count changes during the year, so FY EPS − 9M EPS ≠
  Q4 EPS; for those, the press release is the source.
- **Tradeoffs**: Every derived value cites both filings used, so the arithmetic is auditable.
  Derived values may differ from a press release by rounding (the press release rounds parts).

## D-024: Metric → XBRL concept mapping lives in code
*2026-12-10, Stage 3*

- **Decision**: `spincheck/financials.py` maps each `Metric` to XBRL concepts (in priority
  order) or to a ratio of two metrics.
- **Why**: The mapping includes formulas (ratios, which metrics are additive), which are
  clearer and type-checked in Python. Companies use different revenue concepts (NVIDIA:
  `Revenues`; Apple, AMD: `RevenueFromContractWithCustomerExcludingAssessedTax`), handled by
  trying concepts in order.
- **Alternatives**: `config/metrics.yaml` as originally planned in DESIGN.md (no formulas).

## D-025: "Plus or minus X%" on a rate means percentage points
*2026-12-10, Stage 4*

- **Decision**: For dollar forecasts, "plus or minus 2%" is relative ($65.0B ± 2% = $63.7B to
  $66.3B). For forecasts that are themselves percentages ("tax rate of 17.0%, plus or minus
  1%"), the tolerance is read as percentage points (16.0% to 18.0%). "Basis points" are
  always points (50 bps = 0.5 points).
- **Why**: A relative reading (17% × 1% = ±0.17 points) is not how companies or analysts read
  tax-rate guidance, and NVIDIA's later releases state the same ranges explicitly as
  "between 16.0% and 18.0%".
- **Tradeoffs**: An interpretation, written down here so it can be challenged. Ambiguous
  phrasing in other companies' releases should be logged in FAILURES.md if found.

## D-026: Parse SEC tables by rebuilding the column grid
*2026-12-10, Stage 4*

- **Decision**: Expand every cell's `colspan` into absolute grid positions; glue split cells
  (`$` | `57,006`, `22` | `%`) back into one value; label each value with all header cells
  directly above it ("Three Months Ended" + "October 26," + "2025"). Tables without headers
  that directly follow another table are page-break continuations and inherit its columns.
- **Why**: Workiva-generated filings split values across cells and stack headers over
  multiple rows; reading cells left-to-right mislabels columns. The grid makes the citation
  "table, row, column" exact.
- **Alternatives**: `pandas.read_html` (loses the split cells and header stacking); an LLM
  reading tables (violates D-001).

## D-027: Every release value carries its printed precision; unknown units are refused
*2026-12-10, Stage 4*

- **Decision**: Each `ReleaseFact` stores `precision` = half of its last printed digit in
  base units ("$115.8" billions → ±$0.05B). Values in tables whose scale ("in millions") can't
  be found are dropped, not guessed.
- **Why**: From FY2027 NVIDIA prints its summary table in billions with one decimal, so
  "$115.8B" vs XBRL's $115,844M is a rounding difference, not an error (F-008). The rounding
  rules in stage 9 need to know how precise the official number is. A wrong scale would
  produce errors of 1,000x; refusing is safer.

## D-028: Store company-stated changes, but don't trust them as ground truth
*2026-12-10, Stage 4*

- **Decision**: The "Q/Q" and "Y/Y" columns are stored as `change_pct` / `change_pp` facts
  with their comparison type. The resolver (stage 9) computes changes from the levels itself
  and uses the stated ones as a cross-check and citation.
- **Why**: The company's own percentages are rounded and are part of the narrative we're
  checking; computing from levels keeps the checker independent.

## D-029: Real SEC documents are committed as compressed test fixtures
*2026-12-10, Stage 4*

- **Decision**: `tests/fixtures/` holds gzipped copies of the SEC documents the tests use
  (submissions and companyfacts trimmed to needed fields; 11 NVIDIA earnings releases; one
  CFO commentary; one filing index). About 300 KB total.
- **Why**: SEC filings are public records, and testing against the real documents catches
  layout surprises that hand-written samples miss (every failure in F-005 to F-008 came from
  real documents). Compressed fixtures keep CI offline (D-012).
- **Tradeoffs**: Fixtures are a snapshot; new layouts need new fixtures.

## D-030: Guidance outcomes are judged against the target quarter's own press release
*2026-12-10, Stage 5*

- **Decision**: A forecast for quarter N+1 (from quarter N's release) is compared with the
  number in quarter N+1's release, on the same basis (GAAP vs non-GAAP). "Within" allows the
  actual's printed rounding at the range edges.
- **Why**: That is what the company and analysts compare on the call, and it's available the
  same day. XBRL agrees with the release (stage 4 cross-check), so either works; the release
  also covers non-GAAP, which XBRL doesn't.

## D-031: Revisions vs. steps
*2026-12-10, Stage 5*

- **Decision**: Two separate signals:
  - **Revision**: the same target period forecast more than once (NVIDIA's FY2027 tax rate:
    17–19% in Feb 2026, 16–18% from May 2026). A lowered revision is a guidance cut.
  - **Step**: next-quarter guidance compared with the previous quarter's guidance (non-GAAP
    gross margin guided at 74.0% for FY2027 Q3, then 71.5% for Q4). Not a cut, but context
    for claims like "margins remain stable".
- **Why**: NVIDIA only guides one quarter ahead, so true same-period revisions are rare;
  without steps, the guidance-cut check would almost never fire for NVIDIA. Keeping the two
  apart stops us from calling a normal step a "cut".
- **Tradeoffs**: Steps need judgment in stage 9 (a lower forecast can be explained on the
  call, which is not spin).

## D-032: Transcripts are stored normalized, with turns as character ranges
*2026-12-10, Stage 6*

- **Decision**: A `Transcript` holds the full normalized text (`norm-v1`) plus a list of
  turns, each a (speaker, section, char_start, char_end) range into that text. Claims quote
  the same text, so `text[char_start:char_end] == quote` is checkable by code.
- **Why**: One text and many ranges means a quote can always be traced to its speaker and
  section, and nothing is duplicated. Normalizing once, with a version name, keeps stored
  offsets valid (changing normalization = new version, re-derive offsets).
- **Tradeoffs**: Speaker header lines stay in the text, between turns. Harmless: they are
  outside every turn's range.

## D-033: Plain-text transcript format and Q&A detection
*2026-12-10, Stage 6*

- **Decision**: The loader expects the common published layout: a speaker line ("Name --
  Role", or a bare name / "Operator") after a blank line, then paragraphs. Q&A starts at an
  explicit "Questions & Answers" marker, or when the Operator, after an executive has
  spoken, introduces questions ("first question", "question-and-answer").
- **Why**: Prepared remarks are scripted and reviewed by lawyers; Q&A answers are
  unscripted. Knowing which is which matters for the eval (Q&A claims are harder to
  extract) and later for the report.
- **Tradeoffs**: Unusual layouts need a small adapter. A speaker list with roles can be
  supplied (`--role "Jensen Huang=CEO"`) for transcripts that list names without titles.

## D-034: The CFO Commentary is the committed, public transcript stand-in
*2026-12-10, Stage 6*

- **Decision**: `spincheck transcript NVDA-FY2026-Q3` without `--file` builds a one-turn
  "transcript" from NVIDIA's CFO Commentary (tables and boilerplate removed). Full call
  transcripts are loaded with `--file` from `data/` (D-007).
- **Why**: It's a public SEC document written by the CFO, covering the same ground as the
  prepared remarks, so the whole pipeline can run and be tested without licensed text.
- **Tradeoffs**: No Q&A and no CEO remarks; the gold set needs a full transcript for those.

## D-035: A small command-line tool for every stage
*2026-12-10, Stage 6*

- **Decision**: `spincheck calendar | release | guidance | transcript`, with `--offline` to
  use only cached SEC data.
- **Why**: Each stage's output can be inspected and hand-checked without writing code, which
  is how the stage 7 review sheet and the demo will be produced.

## D-036: Claims record the stated direction of a change
*2026-12-10, Stage 7*

- **Decision**: `Claim.direction` (up / down / flat) is stored separately from the number.
  A direction that contradicts the sign of the number is rejected.
- **Why**: Executives often give a direction without a number ("increased sequentially"),
  and "down 1%" is said with a positive number. Keeping direction separate lets both be
  checked, and makes the cherry-picking rule (D-039) simple.
- **Tradeoffs**: One more field for the extraction model to fill in.

## D-037: One atomic claim per checkable fact; guidance uses the midpoint
*2026-12-10, Stage 7*

- **Decision**: "Revenue was a record $57.0 billion, up 62% from a year ago and up 22%
  sequentially" becomes four claims (level, Y/Y, Q/Q, record) that share the same quote.
  Guidance like "$65.0 billion, plus or minus 2%" is stored as the value with the hedge
  words; `guidance_range` is used only when both ends are said ("between 71% and 72%").
- **Why**: Each claim gets its own verdict, so one wrong number in a sentence doesn't hide
  three right ones, and scoring is per fact. Storing what was *said* (not a computed range)
  keeps extraction a copying task.
- **Tradeoffs**: Quotes repeat across claims; spans are sentence-level, not word-level.

## D-038: Gold-set verdicts are judged against V1's sources; synthetic cases are separate
*2026-12-10, Stage 7*

- **Decision**: A gold record's expected verdict is the correct one given the press release,
  CFO Commentary, XBRL and guidance history. Synthetic spin cases (sentences we wrote,
  checked against real filings) live in their own file, are marked `synthetic`, and quote a
  committed text file in `eval/synthetic/`. Every record starts as `draft` and only counts in
  scores after a person marks it `verified` or `corrected`.
- **Why**: Real CFO commentary is lawyered and has almost no spin, so without synthetic cases
  the spin rules would be untested. Keeping them apart means real-world accuracy is never
  inflated by examples we wrote ourselves. Human review makes the answer key trustworthy.
- **Tradeoffs**: Synthetic cases can be easier than real spin; the full call transcript's
  Q&A is needed for realistic cases.

## D-039: Cherry-picking needs the omitted comparison to move the other way, materially
*2026-12-10, Stage 7*

- **Decision**: Flag `cherry_picked_comparison` only when a speaker quotes one standard
  comparison (Y/Y or Q/Q) and the other one moved in the opposite direction by at least 2%
  (relative) or 0.5 points (margins).
- **Why**: Quoting only year-over-year growth is normal. It's spin when the other comparison
  tells the opposite story, e.g. "gross margin up 12 points sequentially" when it fell 2.7
  points from a year ago. The threshold stops a −0.5% wobble from counting.
- **Tradeoffs**: Thresholds are judgment calls; they're constants so the eval can tune them.

## D-040: "Guidance cut" includes next-quarter guidance below the previous outlook
*2026-12-10, Stage 7*

- **Decision**: Flag `guidance_cut` when a forecast is lower than the last forecast for the
  same period (a revision) *or* the next-quarter outlook for a margin or rate is materially
  below the previous quarter's outlook (a step down), and the speaker doesn't acknowledge it.
- **Why**: A revision is the textbook cut, but companies rarely revise quarterly guidance
  mid-quarter. Guiding gross margin 2.5 points lower than last time, without comment, is the
  same kind of quiet bad news.
- **Tradeoffs**: Revenue and expense guidance naturally step up as a company grows, so
  steps are only used for margins (a higher tax rate is neither good nor bad news, so rates
  are left out). "Acknowledged" means a word like "lower" or "decline" in the same
  paragraph (D-042).

## D-041: Non-GAAP gap = an unlabeled number that only matches the flattering adjusted figure
*2026-12-12, Stage 9*

- **Decision**: When a speaker gives a number without saying GAAP or non-GAAP, check GAAP
  first. If only the non-GAAP figure matches, flag `non_gaap_gap` when the two differ by at
  least 5% (or 1 point for margins and rates) *and* non-GAAP looks better. Smaller gaps, or a
  number explicitly labeled non-GAAP, are verified.
- **Why**: Non-GAAP numbers are legitimate when labeled. The spin is letting listeners assume
  the friendlier number is the official one. NVIDIA's non-GAAP operating expenses are 28%
  below GAAP, so "$4.2 billion" unlabeled is a meaningful omission; gross margin differs by
  0.2 points, which isn't.
- **Tradeoffs**: An unlabeled number on a call is sometimes non-GAAP by convention (the
  whole call is non-GAAP). Those will be flagged; the report explains why so a reader can judge.

## D-042: "Did they mention it?" is judged from the paragraph, not just the quote
*2026-12-12, Stage 9*

- **Decision**: The cherry-picking and guidance-cut rules look at the whole paragraph around
  the claim (within the same speaker turn) for the other comparison or for words like
  "lower". Without a transcript, only the quote is used.
- **Why**: Speakers often split a thought across sentences: "Gross margins decreased from a
  year ago... As expected, gross margins increased sequentially." Judging the second sentence
  alone wrongly flagged it as cherry-picking (F-014).
- **Tradeoffs**: A disclosure one paragraph away is missed; a "lower" about something else in
  the paragraph can hide a real cut. Keyword lists are crude; the LLM could classify this in V2.

## D-043: The resolver sees only what was public on the call date
*2026-12-12, Stage 9*

- **Decision**: Official numbers come from, in order: the same-day press release and CFO
  commentary, earlier releases (newest first), then XBRL filed on or before the call date.
  Nothing filed after the call is used.
- **Why**: A claim is judged against what listeners could have checked at the time. Later
  restatements (like a stock split) would otherwise make a true statement look false (F-004).
- **Tradeoffs**: Earlier releases cover more than V1's original plan; e.g. the year-ago cash
  balance is in last year's release (F-015).

## D-044: Precision comes from how the number was said
*2026-12-12, Stage 9*

- **Decision**: "$57.0 billion" must be within $0.05B; "$57 billion" within $0.5B. The digits
  are read from the quote, not the stored float. Hedges widen the window ("about": one full
  step or 2%; "over": a floor). Off by up to one more step in the flattering direction is
  `rounding_up` (misleading); in the cautious direction it's verified. Beyond that, false.
- **Why**: Executives choose their precision. Saying 63% when the truth is 62.49% is a small,
  deliberate-looking overstatement; saying 59 when it's 57 is just wrong.
- **Tradeoffs**: For neutral numbers (tax rates, unknown items) there is no flattering
  direction, so anything outside the window is false.

## D-045: A record needs a year of history on file
*2026-12-12, Stage 9*

- **Decision**: "Record revenue" is verified when the value beats every earlier quarter on
  file, using at least four earlier quarters (XBRL for company totals, past releases and CFO
  commentaries for segments). Fewer than four: unverifiable.
- **Why**: XBRL doesn't carry segment revenue, so segment records rely on past releases. Two
  quarters of history can't support "highest ever".
- **Tradeoffs**: "Record" over the company's whole life is only checked as far back as our data.

## D-046: Score the resolver on gold claims, separately from extraction
*2026-12-12, Stage 9*

- **Decision**: `spincheck eval-resolver` feeds the gold set's hand-labeled claims straight to
  the resolver (as if extraction were perfect) and compares verdicts and flags. Stage 10 will
  score the full pipeline from extracted claims.
- **Why**: When the end result is wrong, this tells whether extraction or resolution is to
  blame.
- **Tradeoffs**: The rules were written while looking at this gold set, so 54/54 is an upper
  bound, not proof. The honest test is claims the rules have never seen: the reviewed set,
  Q&A claims from a full transcript, and other companies.

## D-047: The report puts problems first and proves its own citations
*2026-12-14, Stage 10*

- **Decision**: `spincheck report CALL_ID --claims FILE` resolves every claim and writes
  Markdown to `reports/`: a summary, then misleading and false claims with the quote, the
  spin explained in plain words and every source; then last quarter's outlook vs. results,
  the new outlook vs. the previous one, a table of every claim, and what couldn't be checked.
  Before writing, each citation is checked against the filing it names (table cell exists,
  quoted text sits at its offsets, XBRL fact was in that filing). The command fails if any
  citation doesn't resolve. Synthetic test sentences are labeled wherever they appear.
- **Why**: A reader wants the problems, not 47 green checks. A fact-checker with a broken
  citation is worse than none, so the check is automatic, not a promise.
- **Tradeoffs**: Markdown only for now (renders on GitHub; HTML can come later). The report
  reads claims from a file, so until stage 8 runs it uses the hand-labeled gold claims, which
  it says in the header.

## D-048: Extractors return drafts; code turns them into claims
*2026-12-23, Stage 8*

- **Decision**: An extractor returns `DraftClaim`s: the quote, the number as said, and a period
  relative to the quarter ("year_ago_quarter"). `ground()` rejects a draft if its quote isn't in
  the speaker's turn word for word, its number isn't in the quote, or its segment doesn't exist.
  It then works out fiscal periods and offsets.
- **Why**: A model is good at copying and bad at counting characters and fiscal calendars.
  Anything checkable by code shouldn't be trusted to a model, and rejects are counted by reason.
- **Tradeoffs**: Grounding proves the words were said, not that they were read correctly. A
  draft with the wrong comparison or basis still passes.

## D-049: A rules extractor first, as the baseline
*2026-12-23, Stage 8*

- **Decision**: Build a pattern-based extractor alongside the LLM one, behind the same
  interface, and make it the default.
- **Why**: It is free, repeatable and needs no key, so the demo and CI run the whole pipeline.
  It also gives the LLM something to beat: a model that can't outscore it isn't worth paying for.
- **Alternatives**: LLM only (nothing runs without a key, and no baseline).
- **Tradeoffs**: Patterns fit written, formulaic text. New wording and new segments are missed.

## D-050: Tune on old quarters, freeze, then score new ones
*2026-12-23, Stage 8*

- **Decision**: The rules were written on NVIDIA FY2024 Q4 to FY2026 Q3, committed (70f119d),
  then run on FY2026 Q4 to FY2027 Q3. What they miss there is reported, not patched.
- **Why**: D-046 noted that 54/54 on gold claims was an upper bound. Splitting by time matches
  real use: the next quarter is always unseen.
- **Tradeoffs**: Known misses stay in `rules-v1`. Fixing them makes a v2 that needs newer
  quarters, or another company, for an honest score.

## D-051: Measure with filed text and planted errors, not only labels
*2026-12-23, Stage 8*

- **Decision**: `spincheck eval-pipeline` reports false alarms on filed commentary, the share of
  figures captured, and the share of planted errors caught end to end. An error counts as caught
  when the claim is no longer verified.
- **Why**: Hand labels are slow and the draft set is small. Filed numbers are right almost by
  definition, and a planted error is wrong by construction, so both come with free labels.
- **Tradeoffs**: Planted errors are simple. They say little about subtle spin, and "caught"
  doesn't check that the right flag was raised.

## D-052: Check the model's labels against the quote, not only its numbers
*2026-12-23, Stage 8*

- **Decision**: After the quote and number checks, code also checks the labels. A metric the
  quote doesn't name becomes `other`, which is looked up by the speaker's own words. A unit,
  period or hypothetical that the quote contradicts is rejected. Ranges the model worked out
  itself are dropped.
- **Why**: On the first live runs the model rarely invented a number, but it often put a real one
  under the wrong label (F-021). A better prompt helped less than checking the output did.
- **Alternatives**: More prompt rules (tried first, and cash still came back as net income); a
  second model as judge (breaks D-001).
- **Tradeoffs**: The name patterns are English and need a line per metric.

## D-053: Rules stay the default; the LLM is the wider net
*2026-12-23, Stage 8*

- **Decision**: Keep `rules` as the default extractor and offer `llm` as an option.
- **Why**: On the unseen quarters the LLM captured 84% of figures against 61%, but raised 3 false
  alarms against 0 and caught 84% of planted errors against 95%. For a tool that calls people
  wrong, a false alarm costs more than a missed claim.
- **Alternatives**: LLM by default; merging both outputs (not built or measured).
- **Protocol**: Prompt and checks were tuned on the first 8 quarters and committed (44da9ed)
  before the last 4 were run. A cap on reply length and handling of unusable replies during the
  planted-error test were added after that commit; neither changes what a normal reply says.
