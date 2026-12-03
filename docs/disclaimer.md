# Disclaimer snippet used in the UI

## Visible text

The composer footer on every screen reads:

> **Facts-only. No investment advice.** · Never share PAN, Aadhaar, account numbers, OTPs, emails or phone numbers.

The first sentence is bold; the privacy sentence is regular text, separated by a
middle dot.

## Markup in `web/index.html`

```html
<p class="disclaimer">
  <strong>Facts-only. No investment advice.</strong>
  <span class="disclaimer-sep">·</span>
  Never share PAN, Aadhaar, account numbers, OTPs, emails or phone numbers.
</p>
```

## API field

Every successful `/api/chat` response carries the short form:

```json
"disclaimer": "Facts-only. No investment advice."
```

## Other places the wording appears

- **Welcome pill** (`web/index.html`):
  `Facts-only. No investment advice.`
- **Page metadata** (`<meta name="description">`):
  "Facts-only FAQ assistant for HDFC Mutual Fund schemes, built from five official
  Groww pages. No investment advice."
- **Refusal cards** are labelled "Facts-only guardrail" (advice and performance)
  or "Coverage note" (out of scope); the sticky footer disclaimer stays visible
  underneath.

## What it means in the product

- The assistant answers only with scheme facts drawn from the five indexed Groww
  pages, and cites one official source per answer.
- It refuses buy/sell/hold, portfolio, allocation and "best fund" questions with
  a polite facts-only reply plus the SEBI Investor Education link.
- It refuses returns/CAGR/XIRR/performance questions.
- It does not store conversations, and PII guardrails reject PAN, Aadhaar,
  account numbers, OTPs, emails and phone numbers before retrieval.

This wording is a product disclaimer for the demo, not a legal opinion.
