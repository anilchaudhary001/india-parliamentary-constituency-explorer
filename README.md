# India Parliamentary Constituency Explorer

A source-traceable application for exploring Lok Sabha constituencies and preserving constituency boundaries across delimitation versions. The repository intentionally contains **no fabricated constituency, state, assembly-segment, or boundary records**. Data is published only after import validation and provenance checks.

## Current data status

The initial national master list has not been imported. During implementation, the ECI, Census of India, Local Government Directory, and Data.gov.in websites could not be resolved from the development environment. The ECI 2024 results portal could not be reached either. The expected 543 elected-seat baseline is therefore a reconciliation target, **not a verified dataset loaded into this application**. The dashboard reports loaded records separately and displays the acquisition gap. See [the source inventory](docs/data-sources.md).

## Run locally

Requirements: Docker Compose v2 and a network connection to fetch container images and npm packages.

```sh
cp .env.example .env
docker compose up --build
```

Open <http://localhost:5173>. The API is at <http://localhost:8000>; OpenAPI docs are at <http://localhost:8000/docs>. Until official records are imported, the map and directory show explicit empty states.

## Import policy

Imports require a source-document record and a CSV containing `official_name`, `constituency_number`, `state_code`, and `reservation_category`. The importer rejects duplicate state/number pairs, incomplete rows, and unsupported reservation values. It records an import job and validation results transactionally and will not overwrite an existing constituency. Corrections and new official boundary versions must be preserved as new, cited source documents and version records.

The provided ingestion entry point is:

```sh
docker compose exec api python -m app.ingest --help
```

The first data release should be made only after ECI records are acquired and reconciled. GIS files must be official, retain their original source URL and license metadata, and pass geometry checks before publication.

## Architecture

- `frontend/`: React, TypeScript, MapLibre GL JS, Vite.
- `backend/`: FastAPI and SQLAlchemy.
- `database/`: PostGIS schema with UUID primary keys, immutable versions, provenance, and spatial indexes; Apache AGE adds an open-source graph projection in the same PostgreSQL database.
- `data/source-inventory.json`, `docs/data-sources.md`: source provenance and known gaps.
- `tests/`: dependency-free validation tests for master-list CSVs.

PostGIS remains the authoritative store for records and geometry. Apache AGE 1.8.0 (Apache-2.0, PostgreSQL 18 image pinned by digest in `database/Dockerfile`) provides graph nodes and edges for state, constituency, and version relationships within the same transactional database. The schema stores GeoJSON-interoperable geometries in EPSG:4326. For area calculations it uses EPSG:7755 (India NSF) via PostGIS transformation; areas are not populated for records without verified geometry.

## Data governance

Boundary states distinguish `draft`, `final_notified`, and `effective`. A proposal cannot be represented as legally effective. Source URLs, retrieval dates, versions, publication dates, coverage, verification status, and license notes travel with source-document records and exports. Original source data is never silently replaced.

See [deployment and data operations](docs/operations.md) for database, ingestion, exports, and future delimitation comparisons.
