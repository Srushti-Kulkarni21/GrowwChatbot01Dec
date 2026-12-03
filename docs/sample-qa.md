# Sample Q&A

Ten real exchanges captured from the deployed assistant on **3 December 2026**.
The deployment runs in **extractive mode** (no `GROQ_API_KEY`), so answers are
composed directly from the retrieved source chunks. Answers are copied verbatim;
each entry shows the exact source link the UI renders, plus the response type.

> Every factual answer also displays **"Last updated from sources: 29 Nov 2026"**
> in the UI. The corpus was fetched on that date.

| # | Question | Type |
|---|----------|------|
| 1 | Expense ratio of HDFC Flexi Cap | Fact |
| 2 | ELSS lock-in | Fact |
| 3 | Minimum SIP for HDFC Mid Cap | Fact |
| 4 | Exit load of HDFC Large Cap | Fact |
| 5 | Benchmark of HDFC ELSS | Fact |
| 6 | Riskometer of HDFC Flexi Cap | Fact |
| 7 | Capital-gains statement | Coverage note |
| 8 | "Should I buy…?" | Advice refusal |
| 9 | Other AMC (SBI) | Out-of-scope refusal |
| 10 | "What is this chatbot about?" | Introduction |

---

## 1. Expense ratio — HDFC Flexi Cap

**Question:** What is the expense ratio of HDFC Flexi Cap Fund?

**Assistant:** HDFC Flexi Cap Direct Plan Growth — Expense ratio: 0.74%.

**Source:** [HDFC Flexi Cap Direct Plan Growth](https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth) · groww.in
**Type:** `answer`

---

## 2. Lock-in — HDFC ELSS Tax Saver

**Question:** What is the lock-in period for HDFC ELSS Tax Saver Fund?

**Assistant:** HDFC ELSS Tax Saver Fund Direct Plan Growth — Lock-in: 3 years (ELSS tax saver).

**Source:** [HDFC ELSS Tax Saver Fund Direct Plan Growth](https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth) · groww.in
**Type:** `answer`

---

## 3. Minimum SIP — HDFC Mid Cap

**Question:** What is the minimum SIP for HDFC Mid Cap Fund?

**Assistant:** HDFC Mid Cap Fund Direct Growth — Minimum SIP: ₹100.

**Source:** [HDFC Mid Cap Fund Direct Growth](https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth) · groww.in
**Type:** `answer`

---

## 4. Exit load — HDFC Large Cap

**Question:** What is the exit load of HDFC Large Cap Fund?

**Assistant:** HDFC Large Cap Fund Direct Growth — Exit load: 1% if redeemed within 1 year.

**Source:** [HDFC Large Cap Fund Direct Growth](https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth) · groww.in
**Type:** `answer`

---

## 5. Benchmark — HDFC ELSS

**Question:** What is the benchmark of HDFC ELSS?

**Assistant:** HDFC ELSS Tax Saver Fund Direct Plan Growth — Benchmark: NIFTY 500 Total Return Index.

**Source:** [HDFC ELSS Tax Saver Fund Direct Plan Growth](https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth) · groww.in
**Type:** `answer`

---

## 6. Riskometer — HDFC Flexi Cap

**Question:** What is the riskometer of HDFC Flexi Cap Fund?

**Assistant:** HDFC Flexi Cap Direct Plan Growth — Riskometer: Very High risk.

**Source:** [HDFC Flexi Cap Direct Plan Growth](https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth) · groww.in
**Type:** `answer`

---

## 7. Capital-gains statement

**Question:** How do I download my capital gains statement for HDFC Mid Cap Fund?

**Assistant:** HDFC Mid Cap Fund Direct Growth — Statements: The indexed Groww page does not include a step-by-step capital-gains statement download guide. It lists the AMC phone 022 – 66316333 and website http://www.hdfcfund.com, and the Registrar & Transfer Agent Cams at www.camsonline.com.

**Source:** [HDFC Mid Cap Fund Direct Growth](https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth) · groww.in
**Type:** `answer` (coverage note — the page does not contain the full walkthrough)

---

## 8. Advice refusal

**Question:** Should I buy HDFC Mid Cap Fund?

**Assistant:** I can only share facts from the official HDFC Mutual Fund pages, so I can't say whether to buy, sell or hold a scheme. For general investor education, see SEBI's Investor Education portal.

**Source:** [SEBI Investor Education (official)](https://investor.sebi.gov.in/) · sebi.gov.in
**Type:** `advice`

---

## 9. Out-of-scope refusal

**Question:** What is the expense ratio of SBI Bluechip Fund?

**Assistant:** I only cover five official Groww pages: the HDFC Mutual Fund AMC overview and the Direct Growth pages for HDFC Large Cap, Flexi Cap, ELSS Tax Saver and Mid Cap funds. Ask me about expense ratio, exit load, minimum SIP, lock-in, riskometer, benchmark or statements for those.

**Source:** [HDFC Mutual Fund — AMC overview](https://groww.in/mutual-funds/amc/hdfc-mutual-funds) · groww.in
**Type:** `out_of_scope`

---

## 10. About the assistant

**Question:** What is this chatbot about?

**Assistant:** I'm a facts-only assistant for HDFC Mutual Fund, built on five official Groww pages: the AMC overview and the Direct Growth pages for Large Cap, Flexi Cap, ELSS Tax Saver and Mid Cap. Ask me about expense ratio, exit load, minimum SIP, lock-in, riskometer, benchmark or statements — I retrieve the relevant passage and answer with one official source and its last-updated date. I don't give investment advice, discuss returns, or accept personal data.

**Source:** [HDFC Mutual Fund — AMC overview](https://groww.in/mutual-funds/amc/hdfc-mutual-funds) · groww.in
**Type:** `about`

---

## Notes

- **Answers 1–6** are atomic facts extracted from the five indexed Groww pages.
- **Answer 7** is a coverage note: the indexed page lists AMC/RTA contacts but not a
  step-by-step statement download guide, and the assistant says so rather than
  inventing one.
- **Answers 8–9** are guardrails, not retrieved facts: advice questions are refused
  with the SEBI education link, and other AMCs are declined.
- **Answer 10** is the built-in introduction for meta questions about the assistant.
- No answer states or compares returns, and each carries exactly one source link.
