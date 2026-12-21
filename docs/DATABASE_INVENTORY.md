# GovConnect — Live Database Inventory

**Generated:** 2026-12-21 02:24:33 UTC  
**Total Database Rows:** 1,189  
**Local Raw Archive (`data/raw/`):** 8 files (22.46 MB)

## 1. Table-by-Table Overview

| Table | Rows | Postgres Disk Size | Status |
| :--- | ---: | ---: | :--- |
| `sources` | 8 | 48 kB | Populated |
| `geo_regions` | 36 | 80 kB | Populated |
| `departments` | 236 | 176 kB | Populated |
| `raw_documents` | 8 | 64 kB | Populated |
| `tenders` | 104 | 136 kB | Populated |
| `document_versions` | 107 | 160 kB | Populated |
| `projects` | 50 | 96 kB | Populated |
| `official_directory` | 71 | 64 kB | Populated |
| `ogd_records` | 200 | 264 kB | Populated |
| `entity_links` | 369 | 248 kB | Populated |
| `watchlists` | 0 | 16 kB | Empty (Pending Ingestion) |

## 2. Registered Data Sources (`sources`)

| Source Code | Portal Name | Refresh Tier | Health |
| :--- | :--- | :--- | :--- |
| `cppp_central_tenders_feed` | Central Public Procurement Portal (eProcure / CPPP) | `TIER_1_HOURLY` | DEGRADED_CAPTCHA |
| `igod_gov_directory` | Integrated Government Online Directory (IGOD) | `TIER_3_WEEKLY` | ACTIVE |
| `lgd_geo_spine` | Local Government Directory (LGD) - States & Districts | `TIER_3_WEEKLY` | ACTIVE |
| `ocds_civicdatalab_bootstrap` | CivicDataLab / OCDS Indian Public Procurement Datasets | `TIER_3_WEEKLY` | ACTIVE |
| `ogd_data_gov_in` | Open Government Data Platform India (data.gov.in) | `TIER_2_DAILY` | ACTIVE |
| `public_official_directory_ogd` | Public Official Directory & Sanctioned Strength (india.gov.in / OGD) | `TIER_3_WEEKLY` | ACTIVE |
| `wave4_multistate_ocds_feed` | Multi-State Open Procurement & Corrigendum Feed (HP / KA / MH / RJ) | `TIER_1_HOURLY` | ACTIVE |
| `wb_india_public_projects` | World Bank — India Public Investment Projects API | `TIER_2_DAILY` | ACTIVE |

## 3. Geography & Department Coverage (Wave 1)

### Geography (`geo_regions`)
- **STATE:** 36 records

### Departments (`departments`)
- **CENTRAL:** 154 organizations
- **STATE:** 82 organizations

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
