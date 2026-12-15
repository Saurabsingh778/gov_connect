# GovConnect — Live Database Inventory

**Generated:** 2026-12-15 03:45:48 UTC  
**Total Database Rows:** 335  
**Local Raw Archive (`data/raw/`):** 3 files (166.81 KB)

## 1. Table-by-Table Overview

| Table | Rows | Postgres Disk Size | Status |
| :--- | ---: | ---: | :--- |
| `sources` | 5 | 48 kB | Populated |
| `geo_regions` | 36 | 80 kB | Populated |
| `departments` | 91 | 96 kB | Populated |
| `raw_documents` | 3 | 64 kB | Populated |
| `tenders` | 0 | 48 kB | Empty (Pending Ingestion) |
| `document_versions` | 0 | 32 kB | Empty (Pending Ingestion) |
| `projects` | 0 | 32 kB | Empty (Pending Ingestion) |
| `official_directory` | 0 | 16 kB | Empty (Pending Ingestion) |
| `ogd_records` | 200 | 264 kB | Populated |
| `entity_links` | 0 | 32 kB | Empty (Pending Ingestion) |
| `watchlists` | 0 | 16 kB | Empty (Pending Ingestion) |

## 2. Registered Data Sources (`sources`)

| Source Code | Portal Name | Refresh Tier | Health |
| :--- | :--- | :--- | :--- |
| `cppp_central_tenders_feed` | Central Public Procurement Portal (eProcure / CPPP) | `TIER_1_HOURLY` | ACTIVE |
| `igod_gov_directory` | Integrated Government Online Directory (IGOD) | `TIER_3_WEEKLY` | ACTIVE |
| `lgd_geo_spine` | Local Government Directory (LGD) - States & Districts | `TIER_3_WEEKLY` | ACTIVE |
| `ocds_civicdatalab_bootstrap` | CivicDataLab / OCDS Indian Public Procurement Datasets | `TIER_3_WEEKLY` | ACTIVE |
| `ogd_data_gov_in` | Open Government Data Platform India (data.gov.in) | `TIER_2_DAILY` | ACTIVE |

## 3. Geography & Department Coverage (Wave 1)

### Geography (`geo_regions`)
- **STATE:** 36 records

### Departments (`departments`)
- **CENTRAL:** 38 organizations
- **STATE:** 53 organizations

## 4. Ingested `data.gov.in` OGD Resources (Wave 2)

| Resource ID | Title | Sector | Rows | States Covered | Last Ingested |
| :--- | :--- | :--- | ---: | ---: | :--- |
| `9ef84268-d588-465a-a308-a864a43d0070` | Current Daily Price of Various Commodities from Various Markets (Mandi) - Connec | Agriculture & Markets | 200 | 12 | 2026-12-15 03:33 |

## 5. Current Data Gaps & Recommended Next Additions

Tables currently empty and ready for ingestion:
- `tenders`
- `document_versions`
- `projects`
- `official_directory`
- `entity_links`
- `watchlists`

### How to Refresh This Document
```bash
PYTHONPATH=.:apps/api python -m services.connectors.generate_db_doc
```
