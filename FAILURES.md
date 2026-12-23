# Failure log

A running log of failure cases: wrong extractions, wrong verdicts, data-source surprises,
and how each was handled. Each entry gets an ID so tests and decisions can reference it.

Entries are added when a failure is found, even if the fix is "won't fix". A failure that
became a regression test says so.

## Template

```
## F-NNN: short title
- Found: YYYY-MM-DD, stage N, how it was found (test, eval run, manual review)
- Case: call ID / claim ID / filing
- What happened:
- Expected:
- Root cause:
- Handling: fixed (commit/test) | mitigated | won't fix (why)
- Regression test: path or "none"
```

## Log

## F-001: SEC's `fiscalYearEnd` field is approximate
- Found: 2026-12-10, stage 2, inspecting submissions data
- Case: NVDA submissions API
- What happened: `fiscalYearEnd` is "0131" (January 31), but NVIDIA's FY2026 ended
  2026-01-25. Apple shows "0925" but FY2025 ended 2025-09-27.
- Expected: The actual year-end date.
- Root cause: 52/53-week companies end on a weekday near a month end; SEC stores one
  representative date.
- Handling: Fixed by design. Calendars use each 10-K's reported period end (D-019).
- Regression test: `tests/unit/calendar/test_fiscal.py::test_config_rule_matches_every_filed_year_end`

## F-002: XBRL `fy`/`fp` fields describe the filing, not the number
- Found: 2026-12-10, stage 3 prep, inspecting companyfacts data
- Case: NVDA `us-gaap:Revenues`, quarter ended 2025-10-26 ($57,006M)
- What happened: The same value appears twice: once with `fy=2026, fp=Q3` (its own 10-Q) and
  once with `fy=2027, fp=Q3` (repeated as the prior-year comparison in the next year's 10-Q).
- Expected: Labels that identify the period the number belongs to.
- Root cause: In companyfacts, `fy`/`fp` are copied from the filing that reported the fact.
- Handling: Fixed by design. Facts are matched by their `start`/`end` dates and labeled with
  our own fiscal calendar; `fy`/`fp` are ignored.
- Regression test: `tests/unit/sources/test_xbrl.py::TestCompanyFacts::test_lookup_ignores_misleading_fy_label`

## F-003: Projected 14-week quarter got a 13-week start date
- Found: 2026-12-10, stage 2, unit test
- Case: Apple FY2028 Q1 (projected; FY2028 will be a 53-week year)
- What happened: Start was 2027-10-03 instead of 2027-09-26.
- Root cause: The start of a projected quarter was computed as end − 13 weeks instead of
  the previous quarter's end + 1 day.
- Handling: Fixed. Projected starts now chain from the previous quarter's end.
- Regression test: `tests/unit/calendar/test_fiscal.py::TestApple::test_projection_handles_53_week_year`

## F-004: Stock split changes historical EPS in later filings
- Found: 2026-12-10, stage 3, scanning companyfacts for values that differ between filings
- Case: NVDA diluted EPS, quarter ended 2023-07-30: $2.48 in the 2023 10-Q, $0.25 in the
  2024 10-Q (10-for-1 split, June 2024). Seven NVIDIA periods differ this way.
- What happened: Two "official" values exist for the same period.
- Expected: The value that matches what executives compared against on the call.
- Root cause: Companies restate per-share figures for splits.
- Handling: Fixed by policy D-022 (latest value filed as of the call date).
- Regression test: `tests/unit/sources/test_xbrl.py::TestCompanyFacts::test_original_vs_latest_after_stock_split`

## F-005: "Between X and Y" read as GAAP = X, non-GAAP = Y
- Found: 2026-12-10, stage 4, parsing all NVIDIA releases FY2025–FY2027
- Case: NVDA FY2027 Q3 release: "GAAP and non-GAAP gross margins are expected to be between
  71.0% and 72.0%."
- What happened: The two numbers were assigned to the two bases, as with "74.8% and 75.0%,
  respectively".
- Expected: One range (71.0%–72.0%) for both bases.
- Root cause: The parser treated any two amounts after "GAAP and non-GAAP" as a pair.
- Handling: Fixed. "between … and …" is parsed first as a range for all bases named; the
  range's end no longer stops at the decimal point in "72.0".
- Regression test: `tests/unit/sources/test_press_release.py::TestOutlookPhrasings::test_between_range_applies_to_both_bases`

## F-006: Extra amount after "respectively" broke the GAAP/non-GAAP pairing
- Found: 2026-12-10, stage 4
- Case: NVDA FY2026 Q4 release: "…approximately $7.7 billion and $7.5 billion, respectively,
  inclusive of $1.9 billion of stock-based compensation."
- What happened: Three amounts found; both bases got $7.7B.
- Handling: Fixed. Text after "respectively" / "inclusive of" / "excluding" is cut before
  reading amounts, and the first two amounts pair with the two bases.
- Regression test: `TestOutlookPhrasings::test_respectively_with_trailing_amount`

## F-007: A later sentence's "full year" changed a quarterly forecast to annual
- Found: 2026-12-10, stage 4
- Case: NVDA FY2026 Q1 release: "…operating expenses are expected to be approximately $5.7
  billion and $4.0 billion, respectively. Full year fiscal 2026 operating expense growth is
  expected to be in the mid-30% range."
- Handling: Fixed. Only the words before "expected" decide the target period.
- Regression test: `TestOutlookPhrasings::test_full_year_in_a_later_sentence_does_not_change_target`

## F-008: NVIDIA switched its summary table to billions
- Found: 2026-12-10, stage 4, cross-checking press releases against XBRL
- Case: NVDA FY2027 Q3: summary table shows "$115.8" (billions) vs XBRL $115,844M.
- What happened: The cross-check failed on exact equality.
- Handling: Fixed by D-027: values carry their printed precision; comparisons allow it.
- Regression test: `tests/unit/sources/test_press_release.py::test_press_release_matches_xbrl`

## F-009: Qualitative guidance is not parsed (known limitation)
- Found: 2026-12-10, stage 4
- Case: "Full year fiscal 2026 operating expense growth is expected to be in the mid-30%
  range."; "NVIDIA is not assuming any Data Center compute revenue from China."
- What happened: No guidance item is produced.
- Handling: Won't fix in V1. "Mid-30% range" has no precise bounds; we'd have to invent them.
  If such statements matter for guidance-cut checks, revisit with an explicit mapping
  (e.g. low/mid/high-30s → 30–33/34–36/37–39) and log it as a decision.
- Regression test: none

## F-010: Approximate guidance has no range, so "within" is rarely true
- Found: 2026-12-10, stage 5
- Case: "GAAP operating expenses are expected to be approximately $6.7 billion."
- What happened: low = high = midpoint, so almost every actual is "above" or "below".
- Handling: Mitigated. `vs_midpoint` (percent difference) is reported alongside `position`,
  and `GuidanceItem.approximate` is set. Stage 9 rules should judge approximate guidance by
  the size of the difference, not by position. Revisit with a stated tolerance if needed.
- Regression test: none yet (stage 9)

## F-011: Derived and directly reported values can differ by a few million
- Found: 2026-12-10, stage 7 drafting
- Case: NVDA FY2025 Q3 operating cash flow: $17,629M in the FY2026 Q3 press release,
  $17,627M derived from XBRL (nine-month minus six-month figures).
- What happened: Two official sources differ by $2M.
- Root cause: Year-to-date figures are each rounded to millions (and may be slightly revised
  in later filings), so their difference can be off by a few million.
- Handling: Mitigated. Directly reported quarterly values are preferred over derived ones;
  derivations are labeled (`derivation`) so the resolver can allow a small tolerance.
- Regression test: none (documented behavior)

## F-012: Deriving a quarter crashed for the earliest fiscal year on file
- Found: 2026-12-10, stage 7 drafting (checking "record revenue" across all quarters)
- Case: NVDA FY2021 Q3 operating cash flow
- What happened: `KeyError: FY2021 Q1 predates the filings loaded`.
- Root cause: The YTD-difference derivation asks the calendar for Q1 of the same fiscal year,
  which isn't in the filing history we load.
- Handling: Fixed. Missing calendar periods now mean "no value" instead of an error.
- Regression test: `tests/unit/sources/test_xbrl.py::TestNvidiaQuarters::test_earliest_quarters_on_file_do_not_crash`

## F-013: "Accounts receivable" matched a cash-flow movement instead of the balance
- Found: 2026-12-12, stage 9 first gold run
- Case: NVDA-FY2026-Q3-c36, "Accounts receivable was $33.4 billion"
- What happened: The resolver read -$5,583M and called the claim false.
- Root cause: The cash flow statement has a row named "Accounts receivable" (the change during
  the quarter), which matched the label more exactly than the balance sheet's "Accounts
  receivable, net".
- Handling: Fixed. Rows under a "Changes in ..." heading are skipped when looking up a level,
  and "net" is ignored when matching labels.
- Regression test: `tests/unit/resolve/test_resolver.py::TestLevels::test_balance_sheet_row_not_cash_flow_change`

## F-014: A sequential comparison was flagged as cherry-picked although the year-ago one was given
- Found: 2026-12-12, stage 9 first gold run
- Case: NVDA-FY2026-Q3-c23/c24, "our GAAP and non-GAAP gross margins increased sequentially"
- What happened: Flagged `cherry_picked_comparison` (margins fell year over year).
- Root cause: The rule read only the quoted sentence. The sentence before it says margins
  "decreased from a year ago".
- Handling: Fixed (D-042): the rule reads the surrounding paragraph.
- Regression test: `tests/unit/resolve/test_resolver.py::TestChanges::test_cherry_pick_needs_context_to_clear`

## F-015: A gold label was wrong: "unverifiable" was checkable
- Found: 2026-12-12, stage 9 first gold run
- Case: NVDA-FY2026-Q3-c35, year-ago cash balance of $38.5 billion
- What happened: The resolver verified it; the draft gold label said unverifiable.
- Root cause: The draft assumed only this quarter's release was available. Last year's release
  has that balance sheet, and it was public before the call.
- Handling: Gold draft corrected to verified, citing the FY2025 Q3 release. Lesson: a
  disagreement can mean the answer key is wrong, which is why every record gets human review.
- Regression test: `tests/unit/resolve/test_resolver.py::TestGoldAgreement`

## F-016: "3%" was read at the precision of "$3.0 billion"
- Found: 2026-12-23, stage 8, first run on every quarter
- Case: NVDA FY2025 Q4: "Networking revenue was $3.0 billion, down 9% from a year ago and down
  3% sequentially." The true change is -3.29%.
- What happened: Called false. The precision lookup matched the first "3" in the sentence, the
  dollar amount, and demanded accuracy to 0.1%.
- Handling: Fixed. Dollar amounts and percentages are matched separately.
- Regression test: `tests/unit/resolve/test_resolver.py::TestFoundOnRealFilings`

## F-017: Shareholder returns came out as $0M
- Found: 2026-12-23, stage 8, first run on every quarter
- Case: NVDA FY2025 Q1 to Q3. The cash flow statement's last part is a separate table that
  doesn't repeat "(In millions)".
- What happened: Values were used without a scale, so $7.8 billion was called false.
- Handling: Fixed by applying D-027 to row lookups: no known scale, no value. These claims are
  now unverifiable. Carrying the scale over from the table above would recover them.
- Regression test: same class as F-016

## F-018: A small rise was called "flat, not up"
- Found: 2026-12-23, stage 8, first run on every quarter
- Case: NVDA FY2025 Q3: non-GAAP gross margin "increased from a year ago"; both print as 75.0%.
- What happened: Called false, though the filing can't show a change that small.
- Handling: Fixed. A direction hidden by printed rounding is unverifiable.
- Regression test: same class as F-016

## F-019: A record fiscal year crashed the resolver
- Found: 2026-12-23, stage 8, on the unseen quarters after the extractor was frozen
- Case: NVDA FY2026 Q4: "Fiscal year revenue was a record $215.9 billion."
- What happened: The record rule assumed a quarter and hit an assertion.
- Handling: Fixed. Record years are unverifiable, because only quarterly history is on file.
- Regression test: same class as F-016

## F-020: New segments and wording are missed
- Found: 2026-12-23, stage 8, on the unseen quarters
- Case: NVDA FY2027: "Edge Computing revenue", "ACIE revenue", "marketable debt securities",
  "we expect GAAP and non-GAAP tax rates to be between ..."; and one sentence split by a page
  break in FY2026 Q4.
- What happened: No claim was produced.
- Handling: Not fixed, on purpose (D-050). It is the main thing the LLM extractor should improve.
- Regression test: none

## F-021: The model put real numbers under the wrong label
- Found: 2026-12-23, stage 8, first live runs of the LLM extractor on development quarters
- Case: "Cash, cash equivalents and marketable securities were $26.0 billion" came back as net
  income; "Sales of our H20 products were $4.6 billion" as company revenue; "Accounts receivable
  was $33.4 billion with 53 days sales outstanding" as a $53 receivable.
- What happened: The quote and the number were both in the text, so grounding passed them, and
  the resolver called 45 true statements false.
- Handling: Fixed (D-052). Labels are checked against the quote like numbers are. A metric the
  quote doesn't name becomes `other`; a unit, period or hypothetical the quote contradicts is
  rejected. 45 false alarms became 0 on the same quarters.
- Regression test: `tests/unit/extract/test_llm.py`, cases copied from the real replies

## F-022: A gain was called false because a table shows it in parentheses
- Found: 2026-12-23, stage 8, live LLM run on development quarters
- Case: NVDA FY2025 Q4: "Net gains from ... equity securities ... were $727 million". The cash
  flow statement lists (727), because gains are subtracted there.
- What happened: Called false.
- Handling: Fixed. For figures found by row label, an opposite sign alone is unverifiable.
- Regression test: `tests/unit/resolve/test_resolver.py::TestFoundOnRealFilings`

## F-023: A new segment was filed under an old one
- Found: 2026-12-23, stage 8, live LLM run on the unseen quarters after the extractor was frozen
- Case: NVDA FY2027 Q1: "Edge Computing revenue for the first quarter was $6.4 billion, up 29%
  from a year ago and up 10% sequentially." NVIDIA introduced this segment in 2026.
- What happened: The model picked the closest segment it was offered, Compute & Networking, and
  gave the metric as plain "revenue". The label check allows plain "revenue", because a segment
  can come from the sentence before. All three claims were called false.
- Handling: Not fixed, on purpose (D-050). These are the 3 false alarms in the reported score.
  A check that a segment is named in the quote or just before it would stop this.
- Regression test: none
