"""Command-line interface: `uv run spincheck --help`."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from pathlib import Path

from spincheck.companies import Company
from spincheck.config import Settings
from spincheck.evaluation.gold import GoldRecord, load_gold
from spincheck.evaluation.review import render_sheet
from spincheck.extract import Grounded, LLMError
from spincheck.official import OfficialData
from spincheck.schema import Claim, Unit
from spincheck.sources.edgar.client import EdgarClient, EdgarError
from spincheck.transcript import (
    SourceKind,
    Transcript,
    parse_call_id,
    parse_plain_transcript,
    transcript_from_cfo_commentary,
)
from spincheck.transcript.store import save_transcript


def _client(args: argparse.Namespace) -> EdgarClient:
    if args.sample:
        from spincheck.sample import sample_client

        return sample_client()
    return EdgarClient.from_settings(Settings(), offline=args.offline)


def _extractor(args: argparse.Namespace, company: Company) -> Callable[[Transcript], Grounded]:
    from spincheck.extract import ChatCompletionsClient, extract_with_llm, extract_with_rules

    if args.extractor == "rules":
        return lambda t: extract_with_rules(t, company)
    # The key is only needed here; SEC settings aren't, so --sample works with just a key.
    settings = (
        Settings(sec_user_agent="SpinCheck unused@example.com") if args.sample else Settings()
    )
    llm = ChatCompletionsClient.from_settings(settings)
    return lambda t: extract_with_llm(t, company, llm)


def _fmt(value: float, unit: Unit) -> str:
    if unit is Unit.USD:
        return f"${value / 1e9:,.3f}B" if abs(value) >= 1e9 else f"${value / 1e6:,.1f}M"
    if unit is Unit.USD_PER_SHARE:
        return f"${value:.2f}"
    if unit is Unit.PERCENTAGE_POINTS:
        return f"{value:+.1f} pts"
    return f"{value:.1f}%"


def _quarter(arg: str) -> tuple[int, int]:
    _, period = parse_call_id(f"X-{arg}") if arg.startswith("FY") else parse_call_id(arg)
    assert period.fiscal_quarter is not None
    return period.fiscal_year, period.fiscal_quarter


def cmd_calendar(args: argparse.Namespace) -> int:
    data = OfficialData(_client(args), args.ticker)
    for q in data.calendar.quarters[-args.last :]:
        print(f"{q.label:12} {q.start} to {q.end}  ({q.days} days, {q.source})")
    nxt = data.calendar.quarters[-1]
    fy, fq = (
        (nxt.fiscal_year, nxt.fiscal_quarter + 1)
        if nxt.fiscal_quarter < 4
        else (nxt.fiscal_year + 1, 1)
    )
    p = data.calendar.quarter(fy, fq)
    print(f"{p.label:12} {p.start} to {p.end}  ({p.days} days, {p.source})")
    return 0


def cmd_release(args: argparse.Namespace) -> int:
    data = OfficialData(_client(args), args.ticker)
    fy, fq = _quarter(args.quarter)
    doc = data.release(fy, fq, args.doc)
    if doc is None:
        print(f"no {args.doc} found for {args.ticker} FY{fy} Q{fq}", file=sys.stderr)
        return 1
    print(f"{doc.doc_type} {doc.url}  (filed {doc.filing.filed})\n")
    for f in doc.facts:
        if not args.all and (
            f.period.fiscal_year,
            f.period.fiscal_quarter,
            f.period.span.value,
        ) != (fy, fq, "quarter"):
            continue
        seg = f" [{f.segment}]" if f.segment else ""
        cmp = f" {f.comparison.value}" if f.comparison.value != "none" else ""
        label = f"{f.metric.value}{seg} {f.basis.value} {f.period.label()}{cmp}"
        source = f"{f.table_title} | {f.row_label} | {f.column_label}"
        print(f"{label}: {_fmt(f.value, f.unit)}   <- {source}")
    if doc.guidance:
        print("\nOutlook:")
        for g in doc.guidance:
            rng = (
                f"{_fmt(g.low, g.unit)} to {_fmt(g.high, g.unit)}"
                if g.low != g.high
                else f"~{_fmt(g.midpoint, g.unit)}"
            )
            print(f"  {g.metric.value} {g.basis.value} {g.target.label()}: {rng}")
    return 0


def cmd_guidance(args: argparse.Namespace) -> int:
    data = OfficialData(_client(args), args.ticker)
    history, docs = data.guidance_history(args.quarters)
    print("| Target | Metric | Basis | Guided | Actual | Result | Guided in | Source |")
    print("|---|---|---|---|---|---|---|---|")
    for o in history.outcomes(docs):
        g = o.record.item
        guided = (
            f"{_fmt(g.low, g.unit)} to {_fmt(g.high, g.unit)}"
            if g.low != g.high
            else f"~{_fmt(g.midpoint, g.unit)}"
        )
        actual = _fmt(o.actual, g.unit) if o.actual is not None else "n/a"
        issued = o.record.issued_in
        print(
            f"| {g.target.label()} | {g.metric.value} | {g.basis.value} | {guided} | {actual} | "
            f"{o.position} | FY{issued.fiscal_year} Q{issued.fiscal_quarter} | "
            f"[release]({o.record.citation.document_url}) |"
        )
    revisions = [r for r in history.revisions() if r.direction != "unchanged"]
    if revisions:
        print("\nRevisions of the same target:")
        for r in revisions:
            item = r.later.item
            when = f"{r.earlier.issued_on} -> {r.later.issued_on}"
            print(
                f"- {item.metric.value} {item.basis.value} {item.target.label()}: "
                f"{r.direction} by {r.midpoint_change:+.2f} ({when})"
            )
    return 0


def cmd_transcript(args: argparse.Namespace) -> int:
    ticker, period = parse_call_id(args.call_id)
    assert period.fiscal_quarter is not None
    data = OfficialData(_client(args), ticker)
    if args.file:
        roles = dict(r.split("=", 1) for r in args.role)
        t = parse_plain_transcript(
            Path(args.file).read_text(encoding="utf-8"),
            company=data.company,
            fiscal_year=period.fiscal_year,
            fiscal_quarter=period.fiscal_quarter,
            reference=str(args.file),
            roles=roles,
        )
    else:
        doc = data.release(period.fiscal_year, period.fiscal_quarter, "EX-99.2")
        if doc is None:
            print("no CFO commentary on file; pass --file with a transcript", file=sys.stderr)
            return 1
        t = transcript_from_cfo_commentary(doc, period.fiscal_year, period.fiscal_quarter)
    path = save_transcript(t)
    print(f"{t.call_id}: {len(t.turns)} turns, {len(t.text):,} characters ({t.source.kind.value})")
    for turn in t.turns:
        preview = t.turn_text(turn.index)[:70].replace("\n", " ")
        who = f"{turn.speaker.name} ({turn.speaker.role})"
        print(f"  [{turn.index}] {turn.section.value:16} {who}: {preview}...")
    print(f"saved to {path}")
    return 0


def cmd_gold_review(args: argparse.Namespace) -> int:
    path = Path(args.file)
    records = load_gold(path)
    out = Path(args.out) if args.out else Path("eval/review") / f"{path.stem}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_sheet(path.stem, records), encoding="utf-8")
    print(f"{len(records)} claims -> {out}")
    return 0


def cmd_eval_resolver(args: argparse.Namespace) -> int:
    """Run the resolver on gold claims (as if extraction were perfect) and score it."""
    import json
    import subprocess
    from datetime import date

    from spincheck.evaluation.gold import synthetic_transcript
    from spincheck.evaluation.score import score
    from spincheck.pipeline import load_call
    from spincheck.resolve import CallContext, resolve
    from spincheck.schema import Verdict

    records = [r for f in args.files for r in load_gold(Path(f))]
    if args.reviewed_only:
        records = [r for r in records if r.scored]
    client = _client(args)
    calls: dict[str, tuple[CallContext, Transcript | None]] = {}

    def call(call_id: str) -> tuple[CallContext, Transcript | None]:
        if call_id not in calls:
            calls[call_id] = load_call(client, call_id)
        return calls[call_id]

    def run(r: GoldRecord) -> Verdict:
        ctx, transcript = call(r.claim.call_id)
        t = synthetic_transcript(r, ctx.company) if r.synthetic else transcript
        return resolve(r.claim, ctx, t)

    report = score(records, run)
    title = "Resolver vs gold" + (" (reviewed only)" if args.reviewed_only else " (incl. drafts)")
    print(report.markdown(title))
    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=False
    ).stdout.strip()
    out = Path("eval/results") / f"resolver-{date.today()}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "stage": "resolver",
        "git_commit": commit,
        "gold_files": args.files,
        "reviewed_only": args.reviewed_only,
        **report.to_dict(),
    }
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"\nsaved {out}")
    return 0


def _read_claims(path: Path) -> list[tuple[Claim, GoldRecord | None]]:
    """A JSONL of Claims (from extraction) or of GoldRecords (hand-labeled)."""
    out: list[tuple[Claim, GoldRecord | None]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        if '"gold_id"' in line:
            rec = GoldRecord.model_validate_json(line)
            out.append((rec.claim, rec))
        else:
            out.append((Claim.model_validate_json(line), None))
    return out


def cmd_report(args: argparse.Namespace) -> int:
    from spincheck.evaluation.gold import synthetic_transcript
    from spincheck.pipeline import load_call
    from spincheck.report import ClaimInput, build_report

    ctx, transcript = load_call(_client(args), args.call_id)
    inputs: list[ClaimInput] = []
    claims_source = ", ".join(args.claims)
    if not args.claims:
        if transcript is None:
            print("no transcript; load one with `spincheck transcript`", file=sys.stderr)
            return 1
        grounded = _extractor(args, ctx.company)(transcript)
        inputs = [ClaimInput(c, transcript) for c in grounded.claims]
        claims_source = f"extracted from the transcript ({args.extractor})"
    for f in args.claims:
        for claim, rec in _read_claims(Path(f)):
            if claim.call_id != args.call_id:
                continue
            if rec is not None and rec.synthetic:
                inputs.append(ClaimInput(claim, synthetic_transcript(rec, ctx.company), True))
            else:
                inputs.append(ClaimInput(claim, transcript))
    if not inputs:
        print(f"no claims found for {args.call_id}", file=sys.stderr)
        return 1
    kinds = {
        "sec_filing": "CFO commentary filed with the SEC (8-K Exhibit 99.2)",
        "third_party": "third-party transcript (not redistributed)",
        "asr": "SpinCheck speech-to-text of the webcast",
    }
    t_source = (
        f"[{kinds.get(transcript.source.kind.value, transcript.source.kind.value)}]"
        f"({transcript.source.reference})"
        if transcript is not None and transcript.source.reference.startswith("https://")
        else kinds.get(transcript.source.kind.value, "none")
        if transcript is not None
        else "none"
    )
    report = build_report(ctx, inputs, claims_source=claims_source, transcript_source=t_source)
    out = Path(args.out) if args.out else Path("reports") / f"{args.call_id}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report.markdown, encoding="utf-8")
    n = len(report.resolves)
    print(f"{len(inputs)} claims, {n - report.unresolved_citations}/{n} citations resolve -> {out}")
    return 1 if report.unresolved_citations else 0


def cmd_check(args: argparse.Namespace) -> int:
    """Check one sentence, as if it had been said on the call."""
    from spincheck.pipeline import load_call
    from spincheck.report.markdown import STATUS_NAMES, citation_text
    from spincheck.resolve import resolve

    ctx, _ = load_call(_client(args), args.call)
    assert ctx.period.fiscal_quarter is not None
    t = parse_plain_transcript(
        f"Speaker -- Chief Financial Officer\n{args.sentence}",
        company=ctx.company,
        fiscal_year=ctx.period.fiscal_year,
        fiscal_quarter=ctx.period.fiscal_quarter,
        reference="typed on the command line",
        source_kind=SourceKind.SYNTHETIC,
    )
    claims = _extractor(args, ctx.company)(t).claims
    if not claims:
        print("No checkable claim found in that sentence.")
        return 1
    for c in claims:
        v = resolve(c, ctx, t)
        flags = "".join(f" [{f.value}]" for f in v.flags)
        print(f"{STATUS_NAMES[v.status].upper()}{flags}  {c.metric_raw}")
        print(f"  {v.explanation}")
        for cite in v.citations:
            print(f"  source: {citation_text(cite)}")
    return 0


def cmd_eval_pipeline(args: argparse.Namespace) -> int:
    """Extract, resolve and seed errors on the bundled NVIDIA quarters."""
    import json

    from spincheck.evaluation.pipeline import evaluate_call, gold_recall, summarize
    from spincheck.pipeline import load_call
    from spincheck.sample import DEV_CALLS, HELD_OUT_CALLS, TICKER, sample_client

    args.sample = True
    client = sample_client()
    data = OfficialData(client, TICKER)
    extract = _extractor(args, data.company)
    report: dict[str, object] = {"extractor": args.extractor}
    gold_file = Path("eval/gold/NVDA-FY2026-Q3.jsonl")
    for split, calls in (("development", DEV_CALLS), ("held_out", HELD_OUT_CALLS)):
        results = []
        for call_id in calls:
            ctx, transcript = load_call(client, call_id, data)
            assert transcript is not None
            # Each planted error is another model call, so the LLM gets them on unseen text only.
            seed = args.extractor == "rules" or split == "held_out"
            workers = 1 if args.extractor == "rules" else 8
            r = evaluate_call(ctx, transcript, extract, seed=seed, workers=workers)
            results.append(r)
            if gold_file.stem == call_id:
                found, missed = gold_recall(load_gold(gold_file), [c for c, _ in r.verdicts])
                report["gold"] = {
                    "call": call_id,
                    "found": found,
                    "of": found + len(missed),
                    "missed": missed,
                }
        report[split] = summarize(results)
    out = Path(args.out) if args.out else Path(f"eval/results/pipeline-{args.extractor}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(report, indent=2) + "\n"
    out.write_text(text, encoding="utf-8")
    print(text + f"saved {out}")
    return 0


def cmd_site(args: argparse.Namespace) -> int:
    """The interactive report: every bundled quarter in one self-contained page."""
    from spincheck.pipeline import load_call
    from spincheck.report import ClaimInput, build_report
    from spincheck.report.html import call_data, render_site
    from spincheck.sample import DEV_CALLS, HELD_OUT_CALLS, TICKER, sample_client

    args.sample = True
    client = sample_client()
    data = OfficialData(client, TICKER)
    extract = _extractor(args, data.company)
    calls = []
    for call_id in reversed(DEV_CALLS[1:] + HELD_OUT_CALLS):  # the first has no history on file
        ctx, transcript = load_call(client, call_id, data)
        assert transcript is not None
        inputs = [ClaimInput(c, transcript) for c in extract(transcript).claims]
        report = build_report(ctx, inputs, claims_source="", transcript_source="")
        if report.unresolved_citations:
            print(f"{call_id}: a citation doesn't resolve", file=sys.stderr)
            return 1
        calls.append(call_data(ctx, transcript, report.checked))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_site(calls), encoding="utf-8")
    print(f"{len(calls)} calls, {sum(len(c['claims']) for c in calls)} claims -> {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="spincheck", description="Earnings-call fact-checker")
    p.add_argument("--offline", action="store_true", help="use only cached SEC data")
    p.add_argument(
        "--sample", action="store_true", help="use the NVIDIA filings in this repo: no setup needed"
    )
    p.add_argument(
        "--extractor", choices=("rules", "llm"), default="rules", help="llm needs LLM_API_KEY"
    )
    sub = p.add_subparsers(dest="command", required=True)

    c = sub.add_parser("calendar", help="show a company's fiscal quarters")
    c.add_argument("ticker")
    c.add_argument("--last", type=int, default=8)
    c.set_defaults(func=cmd_calendar)

    r = sub.add_parser("release", help="parse an earnings release (8-K exhibit)")
    r.add_argument("ticker")
    r.add_argument("quarter", help="e.g. FY2026-Q3")
    r.add_argument("--doc", default="EX-99.1", help="EX-99.1 press release, EX-99.2 CFO commentary")
    r.add_argument("--all", action="store_true", help="include comparison periods")
    r.set_defaults(func=cmd_release)

    g = sub.add_parser("guidance", help="guidance vs. actual, as a Markdown table")
    g.add_argument("ticker")
    g.add_argument("--quarters", type=int, default=9)
    g.set_defaults(func=cmd_guidance)

    t = sub.add_parser("transcript", help="load a call transcript into data/transcripts/")
    t.add_argument("call_id", help="e.g. NVDA-FY2026-Q3")
    t.add_argument("--file", help="plain-text transcript; default: NVIDIA CFO commentary")
    t.add_argument("--role", action="append", default=[], help='e.g. --role "Jensen Huang=CEO"')
    t.set_defaults(func=cmd_transcript)

    gr = sub.add_parser("gold-review", help="render a gold JSONL file as a Markdown review sheet")
    gr.add_argument("file", help="e.g. eval/gold/NVDA-FY2026-Q3.jsonl")
    gr.add_argument("--out", help="default: eval/review/<name>.md")
    gr.set_defaults(func=cmd_gold_review)

    ev = sub.add_parser("eval-resolver", help="score the resolver against gold claims")
    ev.add_argument("files", nargs="+", help="gold JSONL files")
    ev.add_argument("--reviewed-only", action="store_true", help="skip unreviewed drafts")
    ev.set_defaults(func=cmd_eval_resolver)

    rp = sub.add_parser("report", help="check a call's claims and write the post-call report")
    rp.add_argument("call_id", help="e.g. NVDA-FY2026-Q3")
    rp.add_argument(
        "--claims", nargs="+", default=[], help="JSONL of claims; default: extract them"
    )
    rp.add_argument("--out", help="default: reports/<call_id>.md")
    rp.set_defaults(func=cmd_report)

    ck = sub.add_parser("check", help="check one sentence against a call's filings")
    ck.add_argument("sentence", help='e.g. "Revenue was $59.0 billion, up 62% from a year ago."')
    ck.add_argument("--call", default="NVDA-FY2026-Q3", help="default: %(default)s")
    ck.set_defaults(func=cmd_check)

    ep = sub.add_parser("eval-pipeline", help="score the whole pipeline on bundled filings")
    ep.add_argument("--out", help="default: eval/results/pipeline-<extractor>.json")
    ep.set_defaults(func=cmd_eval_pipeline)

    st = sub.add_parser("site", help="build the interactive report from bundled filings")
    st.add_argument("--out", default="docs/index.html", help="default: %(default)s")
    st.set_defaults(func=cmd_site)

    args = p.parse_args(argv)
    try:
        result: int = args.func(args)
    except (LLMError, EdgarError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return result


if __name__ == "__main__":
    raise SystemExit(main())
