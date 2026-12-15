# Phase 0 Target Portal Audit (3 Starter Sources)

To validate the entire GovConnect pipeline without stalling on heavy anti-bot CAPTCHAs, Phase 1 launches with three complementary, high-signal public sources.

| # | Source Code | Domain / Category | Access Pattern | Refresh Tier | Why Selected for Phase 1 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | `ogd_data_gov_in_infra` | Public Investments & Schemes (`data.gov.in`) | Official REST API (JSON/CSV) | Tier 2 (Daily) | Official API key access, clean structured schemas, zero CAPTCHA friction, rich district-level project budgets. |
| 2 | `cppp_central_tenders_feed` | Central Public Tenders & Corrigendums (`eprocure.gov.in/cppp`) | Public HTML listings + Notice PDFs | Tier 1 (Every 4h) | High volume of real-world tender notices and corrigendums needed to validate OCR, currency normalization, and clause-level diffs. |
| 3 | `public_official_directory_ogd` | Official Directories & Sanctioned Strength (`india.gov.in` / OGD) | Structured HTML / CSV directories | Tier 3 (Weekly) | Clean public nodal officer and department hierarchy data to validate entity linking and DPDP PII scrubbing. |

## Crawl & Rate-Limit Rules
- Identify GovConnect transparently via a descriptive `User-Agent` header with a contact email.
- Enforce a minimum 2-second delay between sequential HTML requests per domain (`concurrency <= 2`).
- Respect `ETag` and `Last-Modified` headers to minimize load on government servers.
- Never attempt automated CAPTCHA bypasses; if a portal introduces a CAPTCHA wall, mark the connector `DEGRADED_CAPTCHA` and alert operators.
