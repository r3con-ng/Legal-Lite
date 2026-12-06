# Demo guide

This guide walks through the public sample and the private workspace using the fictional rental agreement. The [presentation PDF](demo/Legal-Lite-presentation.pdf), [browser slides](presentation.html), and [short walkthrough recording](demo/legal-lite-demo.webm) work without an API or inference service.

Use only the fictional sample. Never record a real agreement, account, or personal information.

## Sample document

[`rental-agreement.pdf`](../sample_docs/rental-agreement.pdf) and [`rental-agreement.docx`](../sample_docs/rental-agreement.docx) describe a fictional tenancy. No genuine people, properties, or signatures are represented.

| Page | Expected numbered clauses | Expected attention prompts |
|---:|---|---|
| 1 | 1 Term and premises; 2 Monthly rent; 3 Security deposit; 4 Late payment penalty | Refund deadline and fee amount or formula are not specified |
| 2 | 5 Maintenance and repairs; 6 Termination; 7 Written notice; 8 Renewal | Responsibility for repairs, notice period, and renewal opt-out or timing |
| 3 | 9 Liability; 10 Dispute resolution | Broad liability regardless of cause |

The unnumbered introduction precedes clause 1 and is included in the review's section count. The workspace keeps the agreement's own numbering in the original text. Word pages are main-document logical pages. Key figures are INR 12,000 rent, INR 24,000 refundable deposit, rent due by the fifth of each month, and dates from 1 January through 30 November 2026. The deposit balance follows handover, less unpaid rent and documented damage; the agreement does not give a refund deadline. It includes a written-notice delivery clause but no early-termination notice interval.

## Live walkthrough

The walkthrough takes about two minutes.

1. Start the [frontend](../README.md#browser-only-sample). The landing page introduces the project; **Try a sample** opens the prepared review in the workspace. No account, upload, or model call is required. If the API is running, choose **Open workspace**, upload the [same fictional PDF](../sample_docs/rental-agreement.pdf), sign in, and select **Analyze agreement**. Use the prepared sample if the live model is slow or unavailable.
2. Find **Security deposit** on page 1. Compare the original wording with the English explanation. Switch to **हिन्दी (Hindi)** and point out the same INR 24,000 and the deductions. The report and viewer keep the original text.
3. Open **Attention flags**. Select the deposit refund deadline flag and **View source clause**; open **Page 1** and then **Show PDF preview** to verify it. Show the notice flag's **Legal background** link as an example of a general reference, not a legal determination.
4. In **Ask a question**, select **When is my deposit returned?** and choose **Ask**. Show the missing-deadline answer and its page citation. The signed-out sample has three prepared questions, not open-ended model chat.
5. Choose **Export PDF**. The [precomputed sample report](../frontend/public/demo/review.pdf) includes both languages and the evidence. Explain that real uploads and chat are private, local inference is the default, and cloud explanation requests are off unless enabled and expressly selected. Close with: “For document understanding only, not legal advice.”

## Current deployed screenshots

Captured from the live Vercel deployment on 6 December 2026. These show the public landing page at desktop and phone widths; they do not imply that every private-workspace integration has been verified in production.

- [Desktop landing page](demo/live-dashboard.png)
- [Mobile landing page](demo/live-mobile.png)

## Offline screenshots

| Step | Image |
|---|---|
| Project landing and sample entry | [Landing](demo/landing.png) |
| Separate document workspace | [Upload](demo/upload.png) |
| Original compared with Hindi | [Bilingual clause](demo/bilingual-clauses.png) |
| Evidence and source navigation | [Attention flags](demo/attention-flags.png) |
| Traceable statute background | [Legal background](demo/legal-background.png) |
| Qualified answer with page citation | [Grounded chat](demo/grounded-chat.png) |
| Workspace with dark mode | [Dark review](demo/dark-review.png) |
| Phone layout | [Landing](demo/mobile-landing.png) · [Upload](demo/mobile.png) |

## Regenerate assets

From the project root, regenerate the sample files and report:

```bash
python -m sample_docs.generate
```

This requires the [report fonts and Python environment](../README.md#private-workspace). Start the frontend and run the following from `frontend/` after installing Playwright Chromium:

```bash
RECORD_DEMO=1 PACE_DEMO=1 DEMO_ARTIFACT_DIR=../docs/demo npm run test:e2e -- --grep 'offline sample'
```

Copy the `offline sample` test's `video.webm` from `frontend/test-results/` to `docs/demo/legal-lite-demo.webm`, then capture the remaining views:

```bash
DEMO_ARTIFACT_DIR=../docs/demo npm run test:e2e -- --grep 'public landing|mobile view|workspace theme'
```

The [HTML deck](presentation.html) uses local assets and can be printed to PDF from Chromium with background graphics enabled.
