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
- Regression test: added in stage 3

## F-003: Projected 14-week quarter got a 13-week start date
- Found: 2026-12-10, stage 2, unit test
- Case: Apple FY2028 Q1 (projected; FY2028 will be a 53-week year)
- What happened: Start was 2027-10-03 instead of 2027-09-26.
- Root cause: The start of a projected quarter was computed as end − 13 weeks instead of
  the previous quarter's end + 1 day.
- Handling: Fixed. Projected starts now chain from the previous quarter's end.
- Regression test: `tests/unit/calendar/test_fiscal.py::TestApple::test_projection_handles_53_week_year`
