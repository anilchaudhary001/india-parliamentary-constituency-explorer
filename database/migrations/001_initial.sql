CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS age;
LOAD 'age';
BEGIN;
SET LOCAL search_path = ag_catalog, "$user", public;
SELECT ag_catalog.create_graph('constituency_graph');
COMMIT;

CREATE TABLE source_documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization TEXT NOT NULL,
    title TEXT NOT NULL,
    original_url TEXT NOT NULL,
    publication_date DATE,
    data_version TEXT,
    retrieved_at TIMESTAMPTZ,
    geographic_coverage TEXT NOT NULL,
    verification_status TEXT NOT NULL CHECK (verification_status IN ('unverified', 'partially_verified', 'verified', 'rejected')),
    license_name TEXT,
    license_url TEXT,
    usage_restrictions TEXT,
    sha256 TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE states (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    official_name TEXT NOT NULL UNIQUE,
    official_code TEXT UNIQUE NOT NULL,
    territory_type TEXT NOT NULL CHECK (territory_type IN ('state', 'union_territory')),
    source_document_id UUID NOT NULL REFERENCES source_documents(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE districts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    state_id UUID NOT NULL REFERENCES states(id),
    official_name TEXT NOT NULL,
    official_code TEXT,
    source_document_id UUID NOT NULL REFERENCES source_documents(id),
    UNIQUE (state_id, official_name)
);

CREATE TABLE subdistricts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    district_id UUID NOT NULL REFERENCES districts(id),
    official_name TEXT NOT NULL,
    official_code TEXT,
    source_document_id UUID NOT NULL REFERENCES source_documents(id),
    UNIQUE (district_id, official_name)
);

CREATE TABLE villages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    subdistrict_id UUID NOT NULL REFERENCES subdistricts(id),
    official_name TEXT NOT NULL,
    official_code TEXT,
    source_document_id UUID NOT NULL REFERENCES source_documents(id),
    UNIQUE (subdistrict_id, official_name)
);

CREATE TABLE parliamentary_constituencies (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    state_id UUID NOT NULL REFERENCES states(id),
    official_name TEXT NOT NULL,
    constituency_number INTEGER NOT NULL CHECK (constituency_number > 0),
    reservation_category TEXT NOT NULL CHECK (reservation_category IN ('general', 'SC', 'ST')),
    source_identifier TEXT,
    source_document_id UUID NOT NULL REFERENCES source_documents(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (state_id, constituency_number)
);

CREATE TABLE assembly_constituencies (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    state_id UUID NOT NULL REFERENCES states(id),
    official_name TEXT NOT NULL,
    constituency_number INTEGER,
    reservation_category TEXT CHECK (reservation_category IN ('general', 'SC', 'ST')),
    source_identifier TEXT,
    source_document_id UUID NOT NULL REFERENCES source_documents(id),
    UNIQUE (state_id, constituency_number)
);

CREATE TABLE delimitation_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    state_id UUID REFERENCES states(id),
    title TEXT NOT NULL,
    legal_reference TEXT,
    event_status TEXT NOT NULL CHECK (event_status IN ('draft', 'final_notified', 'effective')),
    publication_date DATE,
    effective_date DATE,
    source_document_id UUID NOT NULL REFERENCES source_documents(id),
    CHECK (event_status != 'effective' OR effective_date IS NOT NULL)
);

CREATE TABLE constituency_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    constituency_id UUID NOT NULL REFERENCES parliamentary_constituencies(id),
    delimitation_event_id UUID NOT NULL REFERENCES delimitation_events(id),
    official_name TEXT NOT NULL,
    constituency_number INTEGER NOT NULL CHECK (constituency_number > 0),
    reservation_category TEXT NOT NULL CHECK (reservation_category IN ('general', 'SC', 'ST')),
    valid_from DATE,
    valid_to DATE,
    source_document_id UUID NOT NULL REFERENCES source_documents(id),
    CHECK (valid_to IS NULL OR valid_from IS NULL OR valid_to >= valid_from),
    UNIQUE (constituency_id, delimitation_event_id)
);

CREATE TABLE constituency_boundaries (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    constituency_version_id UUID NOT NULL UNIQUE REFERENCES constituency_versions(id),
    geom geometry(MultiPolygon, 4326) NOT NULL,
    area_sq_km DOUBLE PRECISION,
    source_document_id UUID NOT NULL REFERENCES source_documents(id),
    CHECK (ST_IsValid(geom)),
    CHECK (area_sq_km IS NULL OR area_sq_km > 0)
);

CREATE TABLE constituency_assembly_segments (
    constituency_version_id UUID NOT NULL REFERENCES constituency_versions(id),
    assembly_constituency_id UUID NOT NULL REFERENCES assembly_constituencies(id),
    source_document_id UUID NOT NULL REFERENCES source_documents(id),
    PRIMARY KEY (constituency_version_id, assembly_constituency_id)
);

CREATE TABLE constituency_villages (
    constituency_version_id UUID NOT NULL REFERENCES constituency_versions(id),
    village_id UUID NOT NULL REFERENCES villages(id),
    source_document_id UUID NOT NULL REFERENCES source_documents(id),
    PRIMARY KEY (constituency_version_id, village_id)
);

CREATE TABLE constituency_districts (
    constituency_version_id UUID NOT NULL REFERENCES constituency_versions(id),
    district_id UUID NOT NULL REFERENCES districts(id),
    source_document_id UUID NOT NULL REFERENCES source_documents(id),
    PRIMARY KEY (constituency_version_id, district_id)
);

CREATE TABLE boundary_changes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    old_boundary_id UUID NOT NULL REFERENCES constituency_boundaries(id),
    new_boundary_id UUID NOT NULL REFERENCES constituency_boundaries(id),
    change_type TEXT NOT NULL CHECK (change_type IN ('added', 'removed', 'transferred', 'modified')),
    geom geometry(MultiPolygon, 4326),
    description TEXT,
    source_document_id UUID NOT NULL REFERENCES source_documents(id),
    CHECK (geom IS NULL OR ST_IsValid(geom))
);

CREATE TABLE data_import_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_document_id UUID NOT NULL REFERENCES source_documents(id),
    file_name TEXT NOT NULL,
    file_sha256 TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('queued', 'running', 'succeeded', 'failed', 'needs_review')),
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ,
    records_read INTEGER NOT NULL DEFAULT 0,
    records_imported INTEGER NOT NULL DEFAULT 0,
    error_summary TEXT
);

CREATE TABLE data_validation_results (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    import_job_id UUID NOT NULL REFERENCES data_import_jobs(id),
    severity TEXT NOT NULL CHECK (severity IN ('info', 'warning', 'error')),
    check_name TEXT NOT NULL,
    record_reference TEXT,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX districts_state_idx ON districts(state_id);
CREATE INDEX subdistricts_district_idx ON subdistricts(district_id);
CREATE INDEX villages_subdistrict_idx ON villages(subdistrict_id);
CREATE INDEX pc_state_idx ON parliamentary_constituencies(state_id);
CREATE INDEX pc_versions_idx ON constituency_versions(constituency_id, valid_from);
CREATE INDEX data_import_source_file_idx ON data_import_jobs(source_document_id, file_sha256);
CREATE INDEX constituency_boundaries_geom_gix ON constituency_boundaries USING GIST(geom);
CREATE INDEX boundary_changes_geom_gix ON boundary_changes USING GIST(geom);

CREATE VIEW published_constituencies AS
SELECT c.id, s.official_name AS state_name, c.official_name, c.constituency_number,
       c.reservation_category, v.id AS version_id, v.valid_from, v.valid_to,
       b.id AS boundary_id, b.geom, b.area_sq_km,
       d.event_status, sd.verification_status AS version_source_verification,
       csd.verification_status AS constituency_source_verification,
       bsd.verification_status AS boundary_source_verification
FROM parliamentary_constituencies c
JOIN states s ON s.id = c.state_id
JOIN source_documents csd ON csd.id = c.source_document_id
JOIN constituency_versions v ON v.constituency_id = c.id
JOIN delimitation_events d ON d.id = v.delimitation_event_id
JOIN source_documents sd ON sd.id = v.source_document_id
LEFT JOIN constituency_boundaries b ON b.constituency_version_id = v.id
LEFT JOIN source_documents bsd ON bsd.id = b.source_document_id
WHERE d.event_status = 'effective' AND v.valid_to IS NULL
  AND sd.verification_status = 'verified'
  AND csd.verification_status = 'verified'
  AND (b.id IS NULL OR bsd.verification_status = 'verified');
