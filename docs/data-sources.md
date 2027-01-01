# Data-source inventory and acquisition status

**Inventory date:** 2027-01-01
**Status:** discovery started; no official source files were acquired or ingested.

## Retrieval limitation

Requests to `eci.gov.in`, `results.eci.gov.in`, `censusindia.gov.in`, `lgdirectory.gov.in`, and `data.gov.in` failed DNS resolution from the project environment. The failure prevented inspection of catalog entries, download links, publication dates, file metadata, and license terms. The inventory records the official entry points and what remains unknown; it does **not** claim that the links were successfully verified or that a GIS dataset exists.

No constituency rows or polygons are checked in. The **543 elected-seat baseline is an expected reconciliation target only** until an official ECI record is acquired, parsed, and checked for one record per elected constituency.

## Source inventory

| Source organization | Entry point / original URL | Intended data | Publication / version | Coverage | Verification and licensing |
|---|---|---|---|---|---|
| Election Commission of India | [eci.gov.in](https://www.eci.gov.in/) | Official constituency master, election records, delimitation materials | Not confirmed | National; dataset-specific | Unverified; portal unreachable here. Terms must be checked against each dataset. |
| Election Commission of India | [Delimitation](https://www.eci.gov.in/delimitation) | Delimitation orders, schedules, maps and any boundary files | Not confirmed | National/state-specific orders | Unverified; no GIS format or downloadable file confirmed. A PDF map is not treated as GIS. |
| Election Commission of India | [2024 Parliamentary Constituency results](https://results.eci.gov.in/PcResultGenJune2024/index.htm) | Results that may support name/number reconciliation | June 2024 portal; file version not confirmed | Constituencies contested in the 2024 general election | Unverified here; results are not the statutory source for geometry. |
| Chief Electoral Officers | State/UT portals reachable from ECI | Constituency lists, assembly-segment schedules, local maps | Per portal, unknown | State/UT-specific | Individual URLs, file versions, and reuse terms still need research. |
| Office of Registrar General & Census Commissioner | [Census of India](https://censusindia.gov.in/) | Population tables and census administrative geography | Census-year and dataset-specific | National, dataset-specific | Unverified here; census geography must not be assumed to align with current constituency versions. |
| Ministry of Panchayati Raj | [Local Government Directory](https://lgdirectory.gov.in/) | Administrative names/codes and local-government hierarchy | Dataset version unknown | Dataset-specific | Unverified here; not presumed to contain constituency boundaries. |
| Open Government Data Platform India | [Data.gov.in](https://www.data.gov.in/) | Searchable government datasets, potentially tabular or GIS | Catalog/resource-specific | Dataset-specific | No matching resource or license confirmed here. |
| Directorate of Printing, Government of India | [e-Gazette](https://egazette.gov.in/) | Official notifications and legal references | Notification-specific | National/state-specific | Unverified here; a notification PDF alone is not a GIS boundary. |

Machine-readable metadata (retrieval date, source URL, publication date, data version, coverage, verification, and license/terms) is recorded in [`data/source-inventory.json`](../data/source-inventory.json). Null means **not confirmed**, not “no publication date” or “public domain.”

## Required acquisition and reconciliation

1. Obtain the current ECI/CEO official PC master and delimitation schedule. Preserve the original bytes and URL; record retrieval timestamp, SHA-256, portal publication date/version, and terms.
2. Parse into a staging table. Compare official name, state/UT, within-state constituency number, and SC/ST/general status. Resolve aliases and numbering against the primary order rather than fuzzy-matching silently.
3. Confirm 543 elected PC records across states/UTs against ECI's official 2024 record, documenting excluded/no-election or changed-status cases if any. Count equality alone is insufficient.
4. Obtain GIS boundaries from ECI/CEO or a government-published authoritative dataset. Record format, CRS, scale/accuracy, vintage, coverage, publication reference, and license. Validate geometry and attribute joins; do not digitize PDFs into “official” polygons.
5. Acquire assembly segment membership from the delimitation order/schedule or official CEO data. Treat district, subdistrict, and village intersections as derived associations unless the source explicitly establishes them.
6. Import each source as a distinct, immutable version. Publish only records whose provenance and legal status have passed review.

## Current gaps

- No official 543-record constituency master list was retrieved, and no national reconciliation was performed.
- No official parliamentary or assembly constituency GIS file was confirmed or retrieved.
- No verified PC-to-assembly mapping, district association, or census population alignment is loaded.
- District, subdistrict/tehsil, village code lists and polygon vintages are unknown.
- Historical GIS versions, state-specific delimitation history, and legally effective dates are not cataloged yet.
- Per-dataset license, redistribution, and derived-data terms remain unknown.

The dashboard and API expose these gaps as empty/unverified state. They do not infer missing rows, colors, polygons, dates, or associations.
