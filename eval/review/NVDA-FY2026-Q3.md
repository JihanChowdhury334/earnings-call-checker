# Review sheet: NVDA-FY2026-Q3

47 claims (47 verified).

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

### c01 · Revenue · Q3 FY2026

> Revenue for the third quarter was a record $57.0 billion, up 62% from a year ago and up 22% sequentially.

**What we think it says:** Revenue in Q3 FY2026 was $57 billion.

**Expected verdict:** `verified`. Official $57,006 (Revenue, Q3 FY26) rounds to the stated 57 billion.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find the table **"Q3 Fiscal 2026 Summary / GAAP"** (find in page: `Revenue`). Row **"Revenue"**, column **"Q3 FY26"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c02 · Revenue · Q3 FY2026

> Revenue for the third quarter was a record $57.0 billion, up 62% from a year ago and up 22% sequentially.

**What we think it says:** Revenue rose 62% year over year (vs Q3 FY2025) in Q3 FY2026.

**Expected verdict:** `verified`. $57,006 vs $35,082: change of +62.49%, which rounds to +62%.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find the table **"Q3 Fiscal 2026 Summary / GAAP"** (find in page: `Revenue`). Row **"Revenue"**, column **"Q3 FY26"**.
2. Same document. Find the table **"Q3 Fiscal 2026 Summary / GAAP"** (find in page: `Revenue`). Row **"Revenue"**, column **"Q3 FY25"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c03 · Revenue · Q3 FY2026

> Revenue for the third quarter was a record $57.0 billion, up 62% from a year ago and up 22% sequentially.

**What we think it says:** Revenue rose 22% quarter over quarter (vs Q2 FY2026) in Q3 FY2026.

**Expected verdict:** `verified`. $57,006 vs $46,743: change of +21.96%, which rounds to +22%.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find the table **"Q3 Fiscal 2026 Summary / GAAP"** (find in page: `Revenue`). Row **"Revenue"**, column **"Q3 FY26"**.
2. Same document. Find the table **"Q3 Fiscal 2026 Summary / GAAP"** (find in page: `Revenue`). Row **"Revenue"**, column **"Q2 FY26"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c04 · Revenue · Q3 FY2026

> Revenue for the third quarter was a record $57.0 billion, up 62% from a year ago and up 22% sequentially.

**What we think it says:** Revenue in Q3 FY2026 was a record (highest of any quarter so far).

**Expected verdict:** `verified`. $57,006M is above every earlier quarter on file (18 quarters checked in XBRL; previous high $46,743M in Q2 FY26).

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find the table **"Q3 Fiscal 2026 Summary / GAAP"** (find in page: `Revenue`). Row **"Revenue"**, column **"Q3 FY26"**.
2. Same document. Find the table **"Q3 Fiscal 2026 Summary / GAAP"** (find in page: `Revenue`). Row **"Revenue"**, column **"Q2 FY26"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c05 · Data Center revenue · Q3 FY2026

> Data Center revenue for the third quarter was a record $51.2 billion, up 66% from a year ago and up 25% sequentially

**What we think it says:** Data Center revenue [segment: data_center] in Q3 FY2026 was $51.2 billion.

**Expected verdict:** `verified`. Official $51,215 (Data Center, Q3 FY26) rounds to the stated 51.2 billion.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26cfocommentary.htm). Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Data Center`). Row **"Data Center"**, column **"Q3 FY26"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c06 · Data Center revenue · Q3 FY2026

> Data Center revenue for the third quarter was a record $51.2 billion, up 66% from a year ago and up 25% sequentially

**What we think it says:** Data Center revenue [segment: data_center] rose 66% year over year (vs Q3 FY2025) in Q3 FY2026.

**Expected verdict:** `verified`. $51,215 vs $30,771: change of +66.44%, which rounds to +66%.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26cfocommentary.htm). Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Data Center`). Row **"Data Center"**, column **"Q3 FY26"**.
2. Same document. Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Data Center`). Row **"Data Center"**, column **"Q3 FY25"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c07 · Data Center revenue · Q3 FY2026

> Data Center revenue for the third quarter was a record $51.2 billion, up 66% from a year ago and up 25% sequentially

**What we think it says:** Data Center revenue [segment: data_center] rose 25% quarter over quarter (vs Q2 FY2026) in Q3 FY2026.

**Expected verdict:** `verified`. $51,215 vs $41,096: change of +24.62%, which rounds to +25%.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26cfocommentary.htm). Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Data Center`). Row **"Data Center"**, column **"Q3 FY26"**.
2. Same document. Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Data Center`). Row **"Data Center"**, column **"Q2 FY26"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c08 · Data Center revenue · Q3 FY2026

> Data Center revenue for the third quarter was a record $51.2 billion, up 66% from a year ago and up 25% sequentially

**What we think it says:** Data Center revenue [segment: data_center] in Q3 FY2026 was a record (highest of any quarter so far).

**Expected verdict:** `verified`. $51,215M is above the previous quarter's $41,096M, itself the prior record. Earlier quarters were lower (each release's Data Center highlight; checked by hand).

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26cfocommentary.htm). Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Data Center`). Row **"Data Center"**, column **"Q3 FY26"**.
2. Same document. Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Data Center`). Row **"Data Center"**, column **"Q2 FY26"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c09 · Data Center compute revenue · Q3 FY2026

> Data Center compute revenue was a record $43.0 billion, up 56% from a year ago and up 27% sequentially.

**What we think it says:** Data Center compute revenue [segment: data_center_compute] in Q3 FY2026 was $43 billion.

**Expected verdict:** `verified`. Official 43,028 (Compute, Q3 FY26) rounds to the stated 43 billion.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26cfocommentary.htm). Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Compute`). Row **"Compute"**, column **"Q3 FY26"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c10 · Data Center compute revenue · Q3 FY2026

> Data Center compute revenue was a record $43.0 billion, up 56% from a year ago and up 27% sequentially.

**What we think it says:** Data Center compute revenue [segment: data_center_compute] rose 56% year over year (vs Q3 FY2025) in Q3 FY2026.

**Expected verdict:** `verified`. 43,028 vs 27,644: change of +55.65%, which rounds to +56%.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26cfocommentary.htm). Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Compute`). Row **"Compute"**, column **"Q3 FY26"**.
2. Same document. Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Compute`). Row **"Compute"**, column **"Q3 FY25"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c11 · Data Center compute revenue · Q3 FY2026

> Data Center compute revenue was a record $43.0 billion, up 56% from a year ago and up 27% sequentially.

**What we think it says:** Data Center compute revenue [segment: data_center_compute] rose 27% quarter over quarter (vs Q2 FY2026) in Q3 FY2026.

**Expected verdict:** `verified`. 43,028 vs 33,844: change of +27.14%, which rounds to +27%.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26cfocommentary.htm). Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Compute`). Row **"Compute"**, column **"Q3 FY26"**.
2. Same document. Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Compute`). Row **"Compute"**, column **"Q2 FY26"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c12 · Networking revenue · Q3 FY2026

> Networking revenue was a record $8.2 billion, up 162% from a year ago

**What we think it says:** Networking revenue [segment: data_center_networking] in Q3 FY2026 was $8.2 billion.

**Expected verdict:** `verified`. Official 8,187 (Networking, Q3 FY26) rounds to the stated 8.2 billion.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26cfocommentary.htm). Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Networking`). Row **"Networking"**, column **"Q3 FY26"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c13 · Networking revenue · Q3 FY2026

> Networking revenue was a record $8.2 billion, up 162% from a year ago

**What we think it says:** Networking revenue [segment: data_center_networking] rose 162% year over year (vs Q3 FY2025) in Q3 FY2026.

**Expected verdict:** `verified`. 8,187 vs 3,127: change of +161.82%, which rounds to +162%.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26cfocommentary.htm). Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Networking`). Row **"Networking"**, column **"Q3 FY26"**.
2. Same document. Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Networking`). Row **"Networking"**, column **"Q3 FY25"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c14 · Networking revenue · Q3 FY2026

> Networking revenue was up 13% sequentially

**What we think it says:** Networking revenue [segment: data_center_networking] rose 13% quarter over quarter (vs Q2 FY2026) in Q3 FY2026.

**Expected verdict:** `verified`. 8,187 vs 7,252: change of +12.89%, which rounds to +13%.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26cfocommentary.htm). Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Networking`). Row **"Networking"**, column **"Q3 FY26"**.
2. Same document. Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Networking`). Row **"Networking"**, column **"Q2 FY26"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c15 · Gaming revenue · Q3 FY2026

> Gaming revenue for the third quarter was up 30% from a year ago

**What we think it says:** Gaming revenue [segment: gaming] rose 30% year over year (vs Q3 FY2025) in Q3 FY2026.

**Expected verdict:** `verified`. 4,265 vs 3,279: change of +30.07%, which rounds to +30%.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26cfocommentary.htm). Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Gaming`). Row **"Gaming"**, column **"Q3 FY26"**.
2. Same document. Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Gaming`). Row **"Gaming"**, column **"Q3 FY25"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c16 · Gaming revenue · Q3 FY2026

> Gaming revenue was down 1% sequentially

**What we think it says:** Gaming revenue [segment: gaming] fell -1% quarter over quarter (vs Q2 FY2026) in Q3 FY2026.

**Expected verdict:** `verified`. 4,265 vs 4,287: change of -0.51%, which rounds to -1%.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26cfocommentary.htm). Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Gaming`). Row **"Gaming"**, column **"Q3 FY26"**.
2. Same document. Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Gaming`). Row **"Gaming"**, column **"Q2 FY26"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c17 · Professional Visualization revenue · Q3 FY2026

> Professional Visualization revenue for the third quarter was up 56% from a year ago and up 26% sequentially

**What we think it says:** Professional Visualization revenue [segment: professional_visualization] rose 56% year over year (vs Q3 FY2025) in Q3 FY2026.

**Expected verdict:** `verified`. 760 vs 486: change of +56.38%, which rounds to +56%.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26cfocommentary.htm). Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Professional Visualization`). Row **"Professional Visualization"**, column **"Q3 FY26"**.
2. Same document. Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Professional Visualization`). Row **"Professional Visualization"**, column **"Q3 FY25"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c18 · Professional Visualization revenue · Q3 FY2026

> Professional Visualization revenue for the third quarter was up 56% from a year ago and up 26% sequentially

**What we think it says:** Professional Visualization revenue [segment: professional_visualization] rose 26% quarter over quarter (vs Q2 FY2026) in Q3 FY2026.

**Expected verdict:** `verified`. 760 vs 601: change of +26.46%, which rounds to +26%.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26cfocommentary.htm). Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Professional Visualization`). Row **"Professional Visualization"**, column **"Q3 FY26"**.
2. Same document. Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Professional Visualization`). Row **"Professional Visualization"**, column **"Q2 FY26"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c19 · Automotive revenue · Q3 FY2026

> Automotive revenue for the third quarter was up 32% from a year ago and up 1% sequentially

**What we think it says:** Automotive revenue [segment: automotive] rose 32% year over year (vs Q3 FY2025) in Q3 FY2026.

**Expected verdict:** `verified`. 592 vs 449: change of +31.85%, which rounds to +32%.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26cfocommentary.htm). Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Automotive`). Row **"Automotive"**, column **"Q3 FY26"**.
2. Same document. Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Automotive`). Row **"Automotive"**, column **"Q3 FY25"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c20 · Automotive revenue · Q3 FY2026

> Automotive revenue for the third quarter was up 32% from a year ago and up 1% sequentially

**What we think it says:** Automotive revenue [segment: automotive] rose 1% quarter over quarter (vs Q2 FY2026) in Q3 FY2026.

**Expected verdict:** `verified`. 592 vs 586: change of +1.02%, which rounds to +1%.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26cfocommentary.htm). Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Automotive`). Row **"Automotive"**, column **"Q3 FY26"**.
2. Same document. Find the table **"CFO Commentary on Third Quarter Fiscal 2026 Results / Revenue by Market Platform"** (find in page: `Automotive`). Row **"Automotive"**, column **"Q2 FY26"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c21 · GAAP gross margins · Q3 FY2026

> GAAP and non-GAAP gross margins for the third quarter decreased from a year ago

**What we think it says:** GAAP gross margins (GAAP) in Q3 FY2026 was .

**Expected verdict:** `verified`. GAAP gross margin 74.6% -> 73.4%: -1.2 points, so it down.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find the table **"Q3 Fiscal 2026 Summary / GAAP"** (find in page: `Gross margin`). Row **"Gross margin"**, column **"Q3 FY26"**.
2. Same document. Find the table **"Q3 Fiscal 2026 Summary / GAAP"** (find in page: `Gross margin`). Row **"Gross margin"**, column **"Q3 FY25"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c22 · Non-GAAP gross margins · Q3 FY2026

> GAAP and non-GAAP gross margins for the third quarter decreased from a year ago

**What we think it says:** Non-GAAP gross margins (non-GAAP) in Q3 FY2026 was .

**Expected verdict:** `verified`. Non-GAAP gross margin 75.0% -> 73.6%: -1.4 points, so it down.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find the table **"Q3 Fiscal 2026 Summary / Non-GAAP"** (find in page: `Gross margin`). Row **"Gross margin"**, column **"Q3 FY26"**.
2. Same document. Find the table **"Q3 Fiscal 2026 Summary / Non-GAAP"** (find in page: `Gross margin`). Row **"Gross margin"**, column **"Q3 FY25"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c23 · GAAP gross margins · Q3 FY2026

> our GAAP and non-GAAP gross margins increased sequentially

**What we think it says:** GAAP gross margins (GAAP) in Q3 FY2026 was .

**Expected verdict:** `verified`. GAAP gross margin 72.4% -> 73.4%: +1.0 points, so it up.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find the table **"Q3 Fiscal 2026 Summary / GAAP"** (find in page: `Gross margin`). Row **"Gross margin"**, column **"Q3 FY26"**.
2. Same document. Find the table **"Q3 Fiscal 2026 Summary / GAAP"** (find in page: `Gross margin`). Row **"Gross margin"**, column **"Q2 FY26"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c24 · Non-GAAP gross margins · Q3 FY2026

> our GAAP and non-GAAP gross margins increased sequentially

**What we think it says:** Non-GAAP gross margins (non-GAAP) in Q3 FY2026 was .

**Expected verdict:** `verified`. Non-GAAP gross margin 72.7% -> 73.6%: +0.9 points, so it up.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find the table **"Q3 Fiscal 2026 Summary / Non-GAAP"** (find in page: `Gross margin`). Row **"Gross margin"**, column **"Q3 FY26"**.
2. Same document. Find the table **"Q3 Fiscal 2026 Summary / Non-GAAP"** (find in page: `Gross margin`). Row **"Gross margin"**, column **"Q2 FY26"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c25 · GAAP operating expenses · Q3 FY2026

> GAAP operating expenses for the third quarter were up 36% from a year ago and up 8% sequentially, and non-GAAP operating expenses were up 38% from a year ago and up 11% sequentially.

**What we think it says:** GAAP operating expenses (GAAP) rose 36% year over year (vs Q3 FY2025) in Q3 FY2026.

**Expected verdict:** `verified`. $5,839 vs $4,287: change of +36.20%, which rounds to +36%.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find the table **"Q3 Fiscal 2026 Summary / GAAP"** (find in page: `Operating expenses`). Row **"Operating expenses"**, column **"Q3 FY26"**.
2. Same document. Find the table **"Q3 Fiscal 2026 Summary / GAAP"** (find in page: `Operating expenses`). Row **"Operating expenses"**, column **"Q3 FY25"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c26 · GAAP operating expenses · Q3 FY2026

> GAAP operating expenses for the third quarter were up 36% from a year ago and up 8% sequentially, and non-GAAP operating expenses were up 38% from a year ago and up 11% sequentially.

**What we think it says:** GAAP operating expenses (GAAP) rose 8% quarter over quarter (vs Q2 FY2026) in Q3 FY2026.

**Expected verdict:** `verified`. $5,839 vs $5,413: change of +7.87%, which rounds to +8%.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find the table **"Q3 Fiscal 2026 Summary / GAAP"** (find in page: `Operating expenses`). Row **"Operating expenses"**, column **"Q3 FY26"**.
2. Same document. Find the table **"Q3 Fiscal 2026 Summary / GAAP"** (find in page: `Operating expenses`). Row **"Operating expenses"**, column **"Q2 FY26"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c27 · non-GAAP operating expenses · Q3 FY2026

> GAAP operating expenses for the third quarter were up 36% from a year ago and up 8% sequentially, and non-GAAP operating expenses were up 38% from a year ago and up 11% sequentially.

**What we think it says:** non-GAAP operating expenses (non-GAAP) rose 38% year over year (vs Q3 FY2025) in Q3 FY2026.

**Expected verdict:** `verified`. $4,215 vs $3,046: change of +38.38%, which rounds to +38%.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find the table **"Q3 Fiscal 2026 Summary / Non-GAAP"** (find in page: `Operating expenses`). Row **"Operating expenses"**, column **"Q3 FY26"**.
2. Same document. Find the table **"Q3 Fiscal 2026 Summary / Non-GAAP"** (find in page: `Operating expenses`). Row **"Operating expenses"**, column **"Q3 FY25"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c28 · non-GAAP operating expenses · Q3 FY2026

> GAAP operating expenses for the third quarter were up 36% from a year ago and up 8% sequentially, and non-GAAP operating expenses were up 38% from a year ago and up 11% sequentially.

**What we think it says:** non-GAAP operating expenses (non-GAAP) rose 11% quarter over quarter (vs Q2 FY2026) in Q3 FY2026.

**Expected verdict:** `verified`. $4,215 vs $3,795: change of +11.07%, which rounds to +11%.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find the table **"Q3 Fiscal 2026 Summary / Non-GAAP"** (find in page: `Operating expenses`). Row **"Operating expenses"**, column **"Q3 FY26"**.
2. Same document. Find the table **"Q3 Fiscal 2026 Summary / Non-GAAP"** (find in page: `Operating expenses`). Row **"Operating expenses"**, column **"Q2 FY26"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c29 · Interest income · Q3 FY2026

> Interest income for the third quarter was $624 million, up from a year ago and sequentially

**What we think it says:** Interest income in Q3 FY2026 was $624 million.

**Expected verdict:** `verified`. Official 624 (Interest income, Three Months Ended October 26, 2025) rounds to the stated 624 million.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find the table **"NVIDIA CORPORATION / CONDENSED CONSOLIDATED STATEMENTS OF INCOME / (In millions, except per share data) / (Unaudited)"** (find in page: `Interest income`). Row **"Interest income"**, column **"Three Months Ended October 26, 2025"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c30 · Interest income · Q3 FY2026

> Interest income for the third quarter was $624 million, up from a year ago and sequentially

**What we think it says:** Interest income in Q3 FY2026 was .

**Expected verdict:** `verified`. Interest income 472M a year ago -> 624M: up.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find the table **"NVIDIA CORPORATION / CONDENSED CONSOLIDATED STATEMENTS OF INCOME / (In millions, except per share data) / (Unaudited)"** (find in page: `Interest income`). Row **"Interest income"**, column **"Three Months Ended October 26, 2025"**.
2. Same document. Find the table **"NVIDIA CORPORATION / CONDENSED CONSOLIDATED STATEMENTS OF INCOME / (In millions, except per share data) / (Unaudited)"** (find in page: `Interest income`). Row **"Interest income"**, column **"Three Months Ended October 27, 2024"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c31 · Net other income · Q3 FY2026

> Net other income for the third quarter was $1.4 billion

**What we think it says:** Net other income in Q3 FY2026 was $1.4 billion.

**Expected verdict:** `verified`. Official 1,363 (Other income, net, Three Months Ended October 26, 2025) rounds to the stated 1.4 billion.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find the table **"NVIDIA CORPORATION / CONDENSED CONSOLIDATED STATEMENTS OF INCOME / (In millions, except per share data) / (Unaudited)"** (find in page: `Other income, net`). Row **"Other income, net"**, column **"Three Months Ended October 26, 2025"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c32 · GAAP effective tax rate · Q3 FY2026

> GAAP effective tax rate for the third quarter was 15.9%

**What we think it says:** GAAP effective tax rate (GAAP) in Q3 FY2026 was 15.9%.

**Expected verdict:** `verified`. Income tax expense 6,026M / income before income tax 37,936M = 15.88%, rounds to 15.9%.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find the table **"NVIDIA CORPORATION / CONDENSED CONSOLIDATED STATEMENTS OF INCOME / (In millions, except per share data) / (Unaudited)"** (find in page: `Income tax expense`). Row **"Income tax expense"**, column **"Three Months Ended October 26, 2025"**.
2. Same document. Find the table **"NVIDIA CORPORATION / CONDENSED CONSOLIDATED STATEMENTS OF INCOME / (In millions, except per share data) / (Unaudited)"** (find in page: `Income before income tax`). Row **"Income before income tax"**, column **"Three Months Ended October 26, 2025"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c33 · Non-GAAP effective tax rate · Q3 FY2026

> Non-GAAP effective tax rate for the third quarter was 17.1%.

**What we think it says:** Non-GAAP effective tax rate (non-GAAP) in Q3 FY2026 was 17.1%.

**Expected verdict:** `verified`. Non-GAAP pre-tax income = $37,752M + $573M; tax = that minus non-GAAP net income $31,767M; rate = 17.11%, rounds to 17.1%.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find the table **"NVIDIA CORPORATION / RECONCILIATION OF GAAP TO NON-GAAP FINANCIAL MEASURES / (In millions, except per share data) / (Unaudited)"** (find in page: `Non-GAAP operating income`). Row **"Non-GAAP operating income"**, column **"Three Months Ended October 26, 2025"**.
2. Same document. Find the table **"NVIDIA CORPORATION / RECONCILIATION OF GAAP TO NON-GAAP FINANCIAL MEASURES / (In millions, except per share data) / (Unaudited)"** (find in page: `Non-GAAP total other income, net`). Row **"Non-GAAP total other income, net"**, column **"Three Months Ended October 26, 2025"**.
3. Same document. Find the table **"NVIDIA CORPORATION / RECONCILIATION OF GAAP TO NON-GAAP FINANCIAL MEASURES / (In millions, except per share data) / (Unaudited)"** (find in page: `Non-GAAP net income`). Row **"Non-GAAP net income"**, column **"Three Months Ended October 26, 2025"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c34 · Cash, cash equivalents and marketable securities · Q3 FY2026

> Cash, cash equivalents and marketable securities were $60.6 billion, up from $38.5 billion a year ago and $56.8 billion a quarter ago.

**What we think it says:** Cash, cash equivalents and marketable securities in Q3 FY2026 was $60.6 billion.

**Expected verdict:** `verified`. Official $60,608 (Cash, cash equivalents and marketable securities, October 26, 2025) rounds to the stated 60.6 billion.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find the table **"NVIDIA CORPORATION / CONDENSED CONSOLIDATED BALANCE SHEETS / (In millions) / (Unaudited) / ASSETS / Current assets:"** (find in page: `Cash, cash equivalents and marketable securities`). Row **"Cash, cash equivalents and marketable securities"**, column **"October 26, 2025"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c35 · Cash, cash equivalents and marketable securities · Q3 FY2025

> Cash, cash equivalents and marketable securities were $60.6 billion, up from $38.5 billion a year ago and $56.8 billion a quarter ago.

**What we think it says:** Cash, cash equivalents and marketable securities in Q3 FY2025 was $38.5 billion.

**Expected verdict:** `verified`. Official $38,487 (Cash, cash equivalents and marketable securities, October 27, 2024) rounds to the stated 38.5 billion.

**Check it:**
1. Open [8-K filed 2024-11-20](https://www.sec.gov/Archives/edgar/data/1045810/000104581024000315/q3fy25pr.htm). Find the table **"(A) Reflects a ten-for-one stock split on June 7, 2024. / NVIDIA CORPORATION / CONDENSED CONSOLIDATED BALANCE SHEETS / (In millions) / (Unaudited) / ASSETS / Current assets:"** (find in page: `Cash, cash equivalents and marketable securities`). Row **"Cash, cash equivalents and marketable securities"**, column **"October 27, 2024"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c36 · Accounts receivable · Q3 FY2026

> Accounts receivable was $33.4 billion

**What we think it says:** Accounts receivable in Q3 FY2026 was $33.4 billion.

**Expected verdict:** `verified`. Official 33,391 (Accounts receivable, net, October 26, 2025) rounds to the stated 33.4 billion.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find the table **"NVIDIA CORPORATION / CONDENSED CONSOLIDATED BALANCE SHEETS / (In millions) / (Unaudited) / ASSETS / Current assets:"** (find in page: `Accounts receivable, net`). Row **"Accounts receivable, net"**, column **"October 26, 2025"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c37 · Inventory · Q3 FY2026

> Inventory was $19.8 billion

**What we think it says:** Inventory in Q3 FY2026 was $19.8 billion.

**Expected verdict:** `verified`. Official 19,784 (Inventories, October 26, 2025) rounds to the stated 19.8 billion.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find the table **"NVIDIA CORPORATION / CONDENSED CONSOLIDATED BALANCE SHEETS / (In millions) / (Unaudited) / ASSETS / Current assets:"** (find in page: `Inventories`). Row **"Inventories"**, column **"October 26, 2025"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c38 · Cash flow from operating activities · Q3 FY2026

> Cash flow from operating activities was $23.8 billion, up from $17.6 billion a year ago and up from $15.4 billion a quarter ago.

**What we think it says:** Cash flow from operating activities in Q3 FY2026 was $23.8 billion.

**Expected verdict:** `verified`. Official 23,750 (Net cash provided by operating activities, Three Months Ended October 26, 2025) rounds to the stated 23.8 billion.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find the table **"NVIDIA CORPORATION / CONDENSED CONSOLIDATED STATEMENTS OF CASH FLOWS / (In millions) / (Unaudited) / Cash flows from operating activities:"** (find in page: `Net cash provided by operating activities`). Row **"Net cash provided by operating activities"**, column **"Three Months Ended October 26, 2025"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c39 · Cash flow from operating activities · Q3 FY2025

> Cash flow from operating activities was $23.8 billion, up from $17.6 billion a year ago and up from $15.4 billion a quarter ago.

**What we think it says:** Cash flow from operating activities in Q3 FY2025 was $17.6 billion.

**Expected verdict:** `verified`. Official 17,629 (Net cash provided by operating activities, Three Months Ended October 27, 2024) rounds to the stated 17.6 billion.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find the table **"NVIDIA CORPORATION / CONDENSED CONSOLIDATED STATEMENTS OF CASH FLOWS / (In millions) / (Unaudited) / Cash flows from operating activities:"** (find in page: `Net cash provided by operating activities`). Row **"Net cash provided by operating activities"**, column **"Three Months Ended October 27, 2024"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c40 · Cash flow from operating activities · Q2 FY2026

> Cash flow from operating activities was $23.8 billion, up from $17.6 billion a year ago and up from $15.4 billion a quarter ago.

**What we think it says:** Cash flow from operating activities in Q2 FY2026 was $15.4 billion.

**Expected verdict:** `verified`. Not in this release. XBRL: six-month cash flow minus first-quarter cash flow (FY2026 Q2 10-Q) = $15,365M, rounds to $15.4B.

**Check it:**
1. Open the filing index [10-Q filed 2025-08-27](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000209/0001045810-25-000209-index.htm) and click the main 10-Q document. Find the cash flow / income statement line for `us-gaap:NetCashProvidedByUsedInOperatingActivities` covering 2025-01-27 to 2025-07-27 (XBRL: the machine-readable tag behind that line).
2. Open the filing index [10-Q filed 2025-05-28](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000116/0001045810-25-000116-index.htm) and click the main 10-Q document. Find the cash flow / income statement line for `us-gaap:NetCashProvidedByUsedInOperatingActivities` covering 2025-01-27 to 2025-04-27 (XBRL: the machine-readable tag behind that line).

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c41 · returned to shareholders · Q3 FY2026

> We returned $12.7 billion to shareholders in the third quarter through $12.5 billion of share repurchases and $243 million of cash dividends.

**What we think it says:** returned to shareholders in Q3 FY2026 was $12.7 billion.

**Expected verdict:** `verified`. Repurchases (12,456)M + dividends (243)M = $12,699M, rounds to $12.7B.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find the table **"NVIDIA CORPORATION / CONDENSED CONSOLIDATED STATEMENTS OF CASH FLOWS / (In millions) / (Unaudited) / Cash flows from operating activities: / Cash flows from financing activities: (continued)"** (find in page: `Payments related to repurchases of common stock`). Row **"Payments related to repurchases of common stock"**, column **"Three Months Ended October 26, 2025"**.
2. Same document. Find the table **"NVIDIA CORPORATION / CONDENSED CONSOLIDATED STATEMENTS OF CASH FLOWS / (In millions) / (Unaudited) / Cash flows from operating activities: / Cash flows from financing activities: (continued)"** (find in page: `Dividends paid`). Row **"Dividends paid"**, column **"Three Months Ended October 26, 2025"**.

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c42 · Revenue · Q4 FY2026

> Revenue is expected to be $65.0 billion, plus or minus 2%.

**What we think it says:** Forecast: Revenue (GAAP) for Q4 FY2026 of $65 billion, hedged: 'plus or minus 2%'.

**Expected verdict:** `verified`. Matches the Outlook in the same-day press release word for word.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find in page: "Revenue is expected to be $65.0 billion, plus or minus 2%."

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c43 · GAAP gross margins · Q4 FY2026

> GAAP and non-GAAP gross margins are expected to be 74.8% and 75.0%, respectively, plus or minus 50 basis points.

**What we think it says:** Forecast: GAAP gross margins (GAAP) for Q4 FY2026 of 74.8%, hedged: 'plus or minus 50 basis points'.

**Expected verdict:** `verified`. Matches the Outlook in the same-day press release word for word.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find in page: "GAAP and non-GAAP gross margins are expected to be 74.8% and 75.0%, respectively, plus or "

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c44 · non-GAAP gross margins · Q4 FY2026

> GAAP and non-GAAP gross margins are expected to be 74.8% and 75.0%, respectively, plus or minus 50 basis points.

**What we think it says:** Forecast: non-GAAP gross margins (non-GAAP) for Q4 FY2026 of 75%, hedged: 'plus or minus 50 basis points'.

**Expected verdict:** `verified`. Matches the Outlook in the same-day press release word for word.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find in page: "GAAP and non-GAAP gross margins are expected to be 74.8% and 75.0%, respectively, plus or "

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c45 · GAAP operating expenses · Q4 FY2026

> GAAP and non-GAAP operating expenses are expected to be approximately $6.7 billion and $5.0 billion, respectively.

**What we think it says:** Forecast: GAAP operating expenses (GAAP) for Q4 FY2026 of $6.7 billion, hedged: 'approximately'.

**Expected verdict:** `verified`. Matches the Outlook in the same-day press release word for word.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find in page: "GAAP and non-GAAP operating expenses are expected to be approximately $6.7 billion and $5."

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c46 · non-GAAP operating expenses · Q4 FY2026

> GAAP and non-GAAP operating expenses are expected to be approximately $6.7 billion and $5.0 billion, respectively.

**What we think it says:** Forecast: non-GAAP operating expenses (non-GAAP) for Q4 FY2026 of $5 billion, hedged: 'approximately'.

**Expected verdict:** `verified`. Matches the Outlook in the same-day press release word for word.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find in page: "GAAP and non-GAAP operating expenses are expected to be approximately $6.7 billion and $5."

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)

### c47 · GAAP tax rates · Q4 FY2026

> GAAP and non-GAAP tax rates are expected to be 17.0%, plus or minus 1%, excluding any discrete items.

**What we think it says:** Forecast: GAAP tax rates (GAAP) for Q4 FY2026 of 17%, hedged: 'plus or minus 1%'.

**Expected verdict:** `verified`. Matches the Outlook in the same-day press release word for word.

**Check it:**
1. Open [8-K filed 2025-11-19](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000228/q3fy26pr.htm). Find in page: "GAAP and non-GAAP tax rates are expected to be 17.0%, plus or minus 1%, excluding any disc"

- [ ] Correct  - [ ] Wrong (note): ______  - [ ] Reject (not a real claim)
