# GovConnect — Live Database Inventory

**Generated:** 2026-12-25 04:41:05 UTC  
**Total Database Rows:** 2,610  
**Local Raw Archive (`data/raw/`):** 203 files (127.63 MB)

## 1. Table-by-Table Overview

| Table | Rows | Postgres Disk Size | Status |
| :--- | ---: | ---: | :--- |
| `sources` | 25 | 48 kB | Populated |
| `geo_regions` | 36 | 80 kB | Populated |
| `departments` | 326 | 224 kB | Populated |
| `raw_documents` | 198 | 232 kB | Populated |
| `tenders` | 104 | 136 kB | Populated |
| `document_versions` | 107 | 160 kB | Populated |
| `projects` | 50 | 96 kB | Populated |
| `official_directory` | 95 | 136 kB | Populated |
| `ogd_records` | 200 | 264 kB | Populated |
| `entity_links` | 1,469 | 696 kB | Populated |
| `watchlists` | 0 | 16 kB | Empty (Pending Ingestion) |

## 2. Registered Data Sources (`sources`)

| Source Code | Portal Name | Refresh Tier | Health |
| :--- | :--- | :--- | :--- |
| `cag_audit_reports` | CAG Performance & Compliance Audits | `TIER_1_HOURLY` | ACTIVE |
| `cga_monthly_accounts` | CGA Live Monthly Union Accounts (cga.nic.in) | `TIER_1_HOURLY` | ACTIVE |
| `cppp_award_of_contract` | CPPP & GeM Award of Contract (AOC) | `TIER_1_HOURLY` | ACTIVE |
| `cppp_central_tenders_feed` | Central Public Procurement Portal (eProcure / CPPP) | `TIER_1_HOURLY` | DEGRADED_CAPTCHA |
| `cppp_gem_tenders` | CPPP & GeM Live Public Tenders | `TIER_1_HOURLY` | ACTIVE |
| `debarment_watchlists` | Contractor Debarment & Banning Watchlists (CPPP / GeM / NHAI / Railways) | `TIER_1_HOURLY` | ACTIVE |
| `district_works_portals` | District Public Works (PMGSY / MPLADS / eGramSwaraj) | `TIER_1_HOURLY` | ACTIVE |
| `dopt_pesb_postings` | DoPT Civil List & PESB PSU Board Postings | `TIER_1_HOURLY` | ACTIVE |
| `gazette_sc_notices` | Official Gazette & Supreme Court Notices | `TIER_1_HOURLY` | ACTIVE |
| `igod_gov_directory` | Integrated Government Online Directory (IGOD) | `TIER_3_WEEKLY` | ACTIVE |
| `lgd_geo_spine` | Local Government Directory (LGD) - States & Districts | `TIER_3_WEEKLY` | ACTIVE |
| `nhai_land_gazettes` | NHAI / MoRTH Section 3A & 3D Land Acquisition Gazettes | `TIER_1_HOURLY` | ACTIVE |
| `ocds_civicdatalab_bootstrap` | CivicDataLab / OCDS Indian Public Procurement Datasets | `TIER_3_WEEKLY` | ACTIVE |
| `ogd_data_gov_in` | Open Government Data Platform India (data.gov.in) | `TIER_2_DAILY` | ACTIVE |
| `parivesh_clearances` | MoEFCC PARIVESH Clearances (EC / FC / CRZ / Wildlife) | `TIER_1_HOURLY` | ACTIVE |
| `pib_press_releases` | PIB Press Releases & Cabinet Decisions | `TIER_1_HOURLY` | ACTIVE |
| `prs_parliament_bills` | PRS Legislative Research & Parliament Bills | `TIER_1_HOURLY` | ACTIVE |
| `public_official_directory_ogd` | Public Official Directory & Sanctioned Strength (india.gov.in / OGD) | `TIER_3_WEEKLY` | ACTIVE |
| `rbi_press_releases` | RBI Sovereign Debt & Monetary Releases | `TIER_1_HOURLY` | ACTIVE |
| `rbi_sdl_gsec_yields` | RBI Weekly SDL & G-Sec Borrowing Yields (rbi.org.in) | `TIER_1_HOURLY` | ACTIVE |
| `sansad_parliament_qa` | Parliamentary Q&A Disclosures (Lok Sabha & Rajya Sabha) | `TIER_1_HOURLY` | ACTIVE |
| `wave4_multistate_ocds_feed` | Multi-State Open Procurement & Corrigendum Feed (HP / KA / MH / RJ) | `TIER_1_HOURLY` | ACTIVE |
| `wave5_union_budget_money_flow` | Union Budget, CGA & RBI Public Money Flow (indiabudget.gov.in) | `TIER_2_DAILY` | ACTIVE |
| `wave6_pru_workforce_intelligence` | DoE Pay Research Unit (PRU), Union Budget Establishment & DoPT Civil List Ledger | `TIER_2_DAILY` | ACTIVE |
| `wb_india_public_projects` | World Bank — India Public Investment Projects API | `TIER_2_DAILY` | ACTIVE |

## 3. Geography & Department Coverage (Wave 1)

### Geography (`geo_regions`)
- **STATE:** 36 records

### Departments (`departments`)
- **CENTRAL:** 231 organizations
- **PSU:** 6 organizations
- **STATE:** 89 organizations

## 4. Ingested `data.gov.in` OGD Resources (Wave 2)

| Resource ID | Title | Sector | Rows | States Covered | Last Ingested |
| :--- | :--- | :--- | ---: | ---: | :--- |
| `9ef84268-d588-465a-a308-a864a43d0070` | Current Daily Price of Various Commodities from Various Markets (Mandi) - Connec | Agriculture & Markets | 200 | 12 | 2026-12-15 03:33 |

## 5. Current Data Gaps & Recommended Next Additions

Tables currently empty and ready for ingestion:
- `watchlists`

### How to Refresh This Document
```bash
PYTHONPATH=.:apps/api python -m mis.generate_db_doc
```
