# Legal sources

The built-in corpus contains **five background overviews** of the Transfer of Property Act, 1882 (Act 4 of 1882, Chapter V), published by India Code, Government of India. Entries are tagged `IN` / `rental_agreement` and are **not statutory quotations or decisions about a specific tenancy**.

## Source of record

- Canonical [India Code act record](https://www.indiacode.nic.in/handle/123456789/2338) and [official PDF](https://www.indiacode.nic.in/bitstream/123456789/2338/1/A1882-04.pdf).
- The overviews and page ranges were verified against the [11 February 2026 archive of the official India Code PDF](https://web.archive.org/web/20260211093104id_/https://www.indiacode.nic.in/bitstream/123456789/2338/1/A1882-04.pdf), because the live host was unavailable during verification.
- The archived PDF contains 46 pages and has SHA-256 `5223fdf06a0aa3ed14ca62cb2b6b923d42e14a159d7f2c8b8f96cbe1800a7a3a`.
- The archive is a fallback reference, not confirmation that the snapshot reflects the latest law. Its capture date is not an effective date.

## Included provisions

| Stable ID | PDF pages | Verified scope of the overview |
|---|---:|---|
| `in-tpa-1882-s105` | [37](https://web.archive.org/web/20260211093104id_/https://www.indiacode.nic.in/bitstream/123456789/2338/1/A1882-04.pdf#page=37) | Definition of a lease and the terms lessor, lessee, premium, and rent. Does not set a private rent amount. |
| `in-tpa-1882-s106` | [38](https://web.archive.org/web/20260211093104id_/https://www.indiacode.nic.in/bitstream/123456789/2338/1/A1882-04.pdf#page=38) | Default duration and notice, absent a contract, local law, or usage to the contrary. Distinguishes lease purposes and describes service of notice. No automatic notice period is supplied to a given agreement. |
| `in-tpa-1882-s107` | [38](https://web.archive.org/web/20260211093104id_/https://www.indiacode.nic.in/bitstream/123456789/2338/1/A1882-04.pdf#page=38) | How leases are made and the registered-instrument rule for the stated classes, including year-to-year leases and terms exceeding one year. Not a complete registration checklist. |
| `in-tpa-1882-s108` | [38–40](https://web.archive.org/web/20260211093104id_/https://www.indiacode.nic.in/bitstream/123456789/2338/1/A1882-04.pdf#page=38) | Default rights and liabilities absent contract or local usage to the contrary, including repairs the lessor is already bound to make, care of the property, and returning possession. Does not allocate a specific repair bill. |
| `in-tpa-1882-s111` | [40–41](https://web.archive.org/web/20260211093104id_/https://www.indiacode.nic.in/bitstream/123456789/2338/1/A1882-04.pdf#page=40) | Ways a lease ends, including expiry, surrender, specified forfeiture, and expiry of duly given notice. Does not establish a right to terminate early. |

## Maintenance

Corpus definitions are in [`backend/app/data/legal-sources.json`](../backend/app/data/legal-sources.json). The API seeds public records on startup and does not crawl legal sites or resolve applicability. A lexical hit or vector rank only indicates possible relevance.

For a corpus update:

1. Verify the publisher, current text, jurisdiction, provision, publication or version fields, and any independently confirmed effective dates.
2. Keep stable IDs unchanged unless the source itself changes.
3. Update the curated overview, keywords, and metadata.
4. Rebuild changed embeddings.
5. Rerun the retrieval fixtures and document the change here.

## Limits

Independent legal review and state-specific coverage are not included. The corpus omits local rent-control and registration or stamp rules, state amendments, case law, and factual determinations. There is no model-provided assurance of validity, enforceability, or compliance.
