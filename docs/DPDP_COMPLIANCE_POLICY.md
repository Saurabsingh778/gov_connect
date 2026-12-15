# GovConnect Public Data & DPDP Compliance Policy (v1.0)

## 1. Legal & Ethical Scope
GovConnect aggregates **strictly publicly disclosed government records** published for public transparency, procurement participation, or official civic contact. GovConnect is an independent public-data platform and is not affiliated with any central, state, or local government body.

All ingestion and storage pipelines must comply with India's **Digital Personal Data Protection (DPDP) Act, 2023** and applicable terms of public open-data licenses (e.g., Government Open Data License - India).

## 2. Official Directory Allow-List (Employee & Officer Data)
Employee-related records are restricted exclusively to publicly published institutional and official contact metadata:

- **Allowed Fields:**
  - `department_id` / Ministry / Office Name
  - `designation` (e.g., Executive Engineer, Chief Project Manager, Nodal Officer)
  - `officer_name` (only when officially published in a public directory or gazette/transfer order)
  - `office_email` (strictly official domains such as `.gov.in`, `.nic.in`, `.org.in`, or PSU corporate domains)
  - `office_landline` (official office exchange numbers only)
  - `jurisdiction` (State, District, Division, Zone)
  - `sanctioned_strength` / `filled_strength` (aggregate departmental counts)
  - `source_doc_id` & `as_of_date` (mandatory provenance)

- **Strictly Prohibited Fields (Blocked & Scrubbed Pre-Persistence):**
  - Personal mobile numbers (10-digit Indian mobile numbers not explicitly marked as official helpline/office desk lines)
  - Aadhaar numbers (12-digit UIDAI patterns)
  - PAN numbers (10-character alphanumeric tax IDs)
  - Passport, Voter ID (EPIC), or Driving License numbers
  - Personal email addresses (`@gmail.com`, `@yahoo.com`, `@outlook.com`, etc.)
  - Home / residential addresses, bank account numbers, IFSC codes of individuals, or medical/caste/personal family details

## 3. Mandatory Technical Enforcement
1. **Pre-Persistence PII Scrubber:** Every text chunk and extracted JSON payload passes through `services/doc_intel/pii_scrubber.py` before writing to PostgreSQL or indexing into `pgvector`.
2. **Immutable Provenance:** Every stored record must retain `source_url`, `fetched_at`, and `raw_doc_id` so any user or authority can verify the original public publication.
3. **Fast Takedown & Correction SLA:** Provide a public takedown/correction channel. Any verified report of accidental personal PII exposure triggers immediate redaction within 24 hours and adds a regression test to the scrubber suite.
