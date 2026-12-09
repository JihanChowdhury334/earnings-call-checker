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

No failures logged yet. Stage 0 (scaffold) is complete.
