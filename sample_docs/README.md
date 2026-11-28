# Sample documents

[`rental-agreement.pdf`](rental-agreement.pdf) and [`rental-agreement.docx`](rental-agreement.docx) describe a fictional agreement. No genuine people, properties or signatures are represented. Use these files for local upload or the [demo](../docs/DEMO.md).

| Page | Expected numbered clauses | Expected attention prompts |
|---:|---|---|
| 1 | 1 Term and premises; 2 Monthly rent; 3 Security deposit; 4 Late payment penalty | Refund deadline and fee amount/formula aren't specified |
| 2 | 5 Maintenance and repairs; 6 Termination; 7 Written notice; 8 Renewal | Responsibility for repairs, notice period, and renewal opt-out/timing |
| 3 | 9 Liability; 10 Dispute resolution | Broad liability regardless of cause |

The unnumbered introduction precedes clause 1 and is included in the review's section count. The workspace keeps the agreement's own numbering in the original text. Word pages are main-document logical pages. The key figures are INR 12,000 rent, INR 24,000 refundable deposit, rent due by the fifth of each month, and dates 1 January through 30 November 2026. The deposit balance follows handover, less unpaid rent and documented damage; the agreement does not give a refund deadline. There is a written-notice delivery clause, but no early termination notice interval.

The sample files, preview images, browser fixture, and bilingual report can be regenerated with `python -m sample_docs.generate`. Run `python -m sample_docs.evaluate` for the [synthetic evaluation](../docs/EVALUATION.md). This directory is reserved for fictional examples; it contains no real agreements, personal names, addresses, identity documents, or signatures.
