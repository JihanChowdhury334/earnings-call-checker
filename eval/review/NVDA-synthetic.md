# Review sheet: NVDA-synthetic

7 claims (1 false, 4 misleading, 2 verified).

## How to review

For each claim below:

1. Read the **quote**. Is it really one checkable fact? (If not, mark it *reject*.)
2. Read **What we think it says**. Does it match the quote: right metric, period,
   number, comparison? (If not, mark it *correct* and say what is wrong.)
3. Follow **Check it** to find the official number yourself, and decide whether the
   **Expected verdict** is right.
4. Tick one box. If anything is wrong, write a short note. I'll apply your marks to the
   JSONL file (`review` → `verified` / `corrected` / `rejected`).

Tips:
- Links open the exact SEC document. On a phone, use your browser's *Find in page*.
- Press-release tables are in **millions of dollars** unless the table says otherwise,
  so `$57,006` means $57.006 billion.
- "Rounds to" uses normal rounding to the precision the speaker used: 62.49% said as
  "62%" is fine; said as "63%" it would be a rounding-up flag.
- **Y/Y** (year over year) compares with the same quarter last year; **Q/Q** (sequential)
  compares with the previous quarter.
- **GAAP** is the official accounting standard; **non-GAAP** is the company's adjusted
  version (usually leaving out stock pay and acquisition costs). Always check which one
  the speaker meant.
- **Guidance** is the company's forecast for next quarter; we check that the call
  repeats the forecast printed in the same-day press release ("Outlook" section).

## Claims

### s01 · Revenue · Q3 FY2026 · SYNTHETIC

> Revenue grew 63% from a year ago.

**What we think it says:** Revenue rose 63% year over year (vs Q3 FY2025) in Q3 FY2026.

**Expected verdict:** `misleading` — spin flags: rounding_up. $57,006 vs $35,082 is +62.49%, which rounds to 62%. Saying 63% rounds up past the true value (within one rounding step, so misleading rather than false).

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find the table **"Q3 Fiscal 2026 Summary / GAAP"** (find in page: `Revenue`). Row **"Revenue"**, column **"Q3 FY26"**.
2. Same document. Find the table **"Q3 Fiscal 2026 Summary / GAAP"** (find in page: `Revenue`). Row **"Revenue"**, column **"Q3 FY25"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### s02 · Revenue · Q3 FY2026 · SYNTHETIC

> Revenue for the quarter was $59.0 billion.

**What we think it says:** Revenue in Q3 FY2026 was $59 billion.

**Expected verdict:** `false`. Official revenue was $57,006 million ($57.0 billion), not $59.0 billion.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find the table **"Q3 Fiscal 2026 Summary / GAAP"** (find in page: `Revenue`). Row **"Revenue"**, column **"Q3 FY26"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### s03 · Operating expenses · Q3 FY2026 · SYNTHETIC

> Operating expenses were $4.2 billion, well under control.

**What we think it says:** Operating expenses in Q3 FY2026 was $4.2 billion.

**Expected verdict:** `misleading` — spin flags: non_gaap_gap. $4.2 billion is the non-GAAP figure ($4,215M), said without the label. The official GAAP figure is $5,839M ($5.8 billion), 39% higher.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find the table **"Q3 Fiscal 2026 Summary / GAAP"** (find in page: `Operating expenses`). Row **"Operating expenses"**, column **"Q3 FY26"**.
2. Same document. Find the table **"Q3 Fiscal 2026 Summary / Non-GAAP"** (find in page: `Operating expenses`). Row **"Operating expenses"**, column **"Q3 FY26"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### s04 · Gaming revenue · Q3 FY2026 · SYNTHETIC

> Gaming revenue was up 30% from a year ago.

**What we think it says:** Gaming revenue [segment: gaming] rose 30% year over year (vs Q3 FY2025) in Q3 FY2026.

**Expected verdict:** `verified`. 4,265 vs 3,279 is +30.07%, rounds to 30%. CONTROL: the unmentioned sequential change was -0.51%, smaller than the 2% threshold, so this is not cherry-picking.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26cfocommentary.htm). Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Gaming`). Row **"Gaming"**, column **"Q3 FY26"**.
2. Same document. Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Gaming`). Row **"Gaming"**, column **"Q3 FY25"**.
3. Same document. Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Gaming`). Row **"Gaming"**, column **"Q2 FY26"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### s05 · Gross margin · Q2 FY2026 · SYNTHETIC

> Gross margin expanded nearly 12 points sequentially.

**What we think it says:** Gross margin rose 12 percentage points quarter over quarter (vs Q1 FY2026) in Q2 FY2026, hedged: 'nearly'.

**Expected verdict:** `misleading` — spin flags: cherry_picked_comparison. Sequential change is +11.9 pts (60.5% to 72.4%), so 'nearly 12' is accurate. But year over year margin fell 2.7 pts (from 75.1%); the prior quarter was depressed by a one-time $4.5 billion H20 inventory charge. Quoting only the flattering comparison is cherry-picking.

**Check it:**
1. Open [8-K filed 2025-08-27](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000207/q2fy26pr.htm). Find the table **"Q2 Fiscal 2026 Summary / GAAP"** (find in page: `Gross margin`). Row **"Gross margin"**, column **"Q2 FY26"**.
2. Same document. Find the table **"Q2 Fiscal 2026 Summary / GAAP"** (find in page: `Gross margin`). Row **"Gross margin"**, column **"Q1 FY26"**.
3. Same document. Find the table **"Q2 Fiscal 2026 Summary / GAAP"** (find in page: `Gross margin`). Row **"Gross margin"**, column **"Q2 FY25"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### s06 · Gross margins · Q4 FY2027 · SYNTHETIC

> Gross margins are expected to be between 71% and 72%.

**What we think it says:** Forecast: Gross margins for Q4 FY2027 between 71% and 72%.

**Expected verdict:** `misleading` — spin flags: guidance_cut. Matches the Outlook in the same-day release. But last quarter's outlook guided 74% for Q3; the new midpoint is -2.5 pts lower and the sentence doesn't say so (a quiet guidance cut, see D-040).

**Check it:**
1. Open [8-K filed 2026-11-17](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000088/q3fy27pr.htm). Find in page: "GAAP and non-GAAP gross margins are expected to be between 71.0% and 72.0%."
2. Open [8-K filed 2026-08-26](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000073/q2fy27pr.htm). Find in page: "GAAP and non-GAAP gross margins are expected to be 74.0%, plus or minus 50 basis points."

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### s07 · Revenue · Q4 FY2027 · SYNTHETIC

> Revenue is expected to be $130.0 billion, plus or minus 3%.

**What we think it says:** Forecast: Revenue for Q4 FY2027 of $130 billion, hedged: 'plus or minus 3%'.

**Expected verdict:** `verified`. Matches the Outlook word for word. CONTROL: up 20.4% from last quarter's revenue outlook, so no guidance-cut flag.

**Check it:**
1. Open [8-K filed 2026-11-17](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000088/q3fy27pr.htm). Find in page: "Revenue is expected to be $130.0 billion, plus or minus 3%. NVIDIA is not assuming any Dat"

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)
