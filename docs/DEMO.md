# Demo: understand a rental agreement, with evidence

**Use only the fictional sample.** The [presentation PDF](demo/Legal-Lite-presentation.pdf), [browser slides](presentation.html), and [short walkthrough recording](demo/legal-lite-demo.webm) all work without an API or inference service.

## Live walkthrough (about 2 minutes)

1. Start the [frontend](../README.md#try-the-sample-without-an-api-or-model) and choose **Try a sample**. No account, upload, or model call is required. If the private workspace is running, you can also sign in, upload the [same fictional PDF](../sample_docs/rental-agreement.pdf), and choose **Analyze agreement**. Use the prepared sample if the live model is slow or unavailable.
2. Find **Security deposit** on page 1. Compare the original wording with the English explanation. Switch to **Hindi** and point out the same INR 24,000 and the deductions. The report and viewer keep the original text.
3. Open **Attention flags**. Select the deposit refund deadline flag and **View source clause**; open **Page 1** and then **Show PDF preview** to verify it. Show the notice flag's **Legal background** link as an example of a general reference, not a legal determination.
4. In **Ask a question**, select **When is my deposit returned?** and click **Ask**. Show the missing-deadline answer and its page citation. The signed-out sample has three prepared questions, not open-ended model chat.
5. Choose **Export PDF**. The [precomputed sample report](../frontend/public/demo/review.pdf) includes both languages and the evidence. Explain that real uploads and chat are private, local inference is the default, and cloud explanation requests are off unless enabled and expressly selected. Close with: “For document understanding only, not legal advice.”

## Offline screenshots

| Step | Image |
|---|---|
| Landing and safe sample entry | [Upload / try sample](demo/upload.png) |
| Original compared with Hindi | [Bilingual clause](demo/bilingual-clauses.png) |
| Evidence and source navigation | [Attention flags](demo/attention-flags.png) |
| Traceable statute background | [Legal background](demo/legal-background.png) |
| Qualified answer with page citation | [Grounded chat](demo/grounded-chat.png) |
| Phone layout | [Mobile](demo/mobile.png) |

## Regenerate

From the project root, run `python -m sample_docs.generate` (needs the [report fonts](../README.md#run-the-private-workspace-locally)). Start the frontend and run this from `frontend/` after installing Playwright Chromium:

```bash
RECORD_DEMO=1 PACE_DEMO=1 DEMO_ARTIFACT_DIR=../docs/demo npm run test:e2e -- --grep 'offline sample'
```

Copy only this signed-out test's `video.webm` from `frontend/test-results/` to `docs/demo/legal-lite-demo.webm`. The mobile screenshot is captured by the independent `mobile view` test with `DEMO_ARTIFACT_DIR=../docs/demo`. Never use recordings of users or their agreements. The [HTML deck](presentation.html) uses local assets and can be printed to PDF from Chromium with background graphics enabled.
