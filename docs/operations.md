# Deployment and data operations

## Services

`docker compose up --build` starts a PostGIS 18 database, FastAPI service, and Vite React frontend. Set a non-default database password in `.env` before use. The initial SQL schema runs only when the Postgres data volume is first created; schema evolution should be delivered as migrations, never by deleting an existing data volume.

The database image copies Apache AGE 1.8.0 from its PG18-compatible Apache-2.0 image pinned by immutable digest. PostGIS is authoritative for official records, geometry, and spatial differences. AGE stores graph relationships such as state-to-constituency and constituency-to-version in the same PostgreSQL transaction, avoiding a separately synchronized graph database. Geometry is intentionally not duplicated in graph nodes.

## API

- `GET /api/v1/health` — service health.
- `GET /api/v1/overview` — loaded-record counts and state/UT distribution.
- `GET /api/v1/constituencies` — paginated verified effective constituency list with optional `q`, `state`, `reservation`, `page`, and `page_size`.
- `GET /api/v1/constituencies/{id}` — current record and verified assembly/district/version details.
- `GET /api/v1/boundaries` — GeoJSON of verified effective boundaries only.
- `GET /api/v1/sources` — source inventory and current acquisition gaps.
- `GET /api/v1/exports/constituencies.csv` and `/api/v1/exports/boundaries.geojson` — exports include source/version fields; they export only verified effective records.

Interactive OpenAPI docs are served at `/docs`.

## Import protocol

Register a `source_documents` row only after the original official resource has been acquired and its exact URL, retrieval time, source organization, publication date/version, coverage, SHA-256, verification status, and usage terms are recorded. Run an import inside one database transaction. Failed validation must roll back record inserts while leaving an auditable job and validation result. Duplicate state/number pairs are errors; corrections are new source/version records, not silent overwrites.

The first importer accepts UTF-8 CSV metadata rows with `official_name,constituency_number,state_code,reservation_category`. It deliberately does not treat arbitrary CSV as verified: the referenced source document must already be verified. State rows must already exist and point to verified sources. The importer also requires the exact legal instrument title, legal reference, and effective date; it creates a distinct effective event and versions without overwriting prior data. GIS formats require geometry repair decisions to be reviewed and recorded; no automatic repair silently changes an official geometry. GeoJSON uses EPSG:4326. Calculate area from a valid projected geometry (EPSG:7755) and retain the original geometry/source.

Example after an administrator has registered and verified the source and loaded the state master:

```sh
docker compose exec api python -m app.ingest /app/data/raw/official-master.csv \
  --source-document-id <registered-source-uuid> \
  --event-title "<exact title from the official instrument>" \
  --legal-reference "<exact official reference>" \
  --effective-date YYYY-MM-DD
```

## Delimitation comparisons

Each legal/draft state is explicit on `delimitation_events`: `draft`, `final_notified`, or `effective`. Only `effective` plus a verified source can appear in the current map and exports. Compare two verified boundary versions with PostGIS intersections and differences; label resulting added/removed/transferred geometry as a derived comparison, cite both inputs, and retain both source geometries. Do not compare versions whose coverage or CRS is unverified.
