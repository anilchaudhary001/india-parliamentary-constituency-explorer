import csv
import json
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db

settings = get_settings()
app = FastAPI(
    title="India Parliamentary Constituency Explorer API",
    version="0.1.0",
    description="Source-traceable constituency and boundary data. Unverified records are never published.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["*"],
)


@app.get("/api/v1/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/v1/overview")
def overview(db: Annotated[Session, Depends(get_db)]) -> dict:
    rows = db.execute(
        text(
            """
            SELECT s.official_code AS state_code, s.official_name AS state_name,
                   s.territory_type,
                   count(DISTINCT c.id) FILTER (
                       WHERE csd.verification_status = 'verified'
                         AND e.event_status = 'effective' AND v.valid_to IS NULL
                         AND vsd.verification_status = 'verified'
                   )::int AS constituency_count,
                   count(DISTINCT b.id) FILTER (
                       WHERE csd.verification_status = 'verified'
                         AND e.event_status = 'effective' AND v.valid_to IS NULL
                         AND vsd.verification_status = 'verified'
                         AND bsd.verification_status = 'verified'
                   )::int AS verified_boundary_count,
                   count(DISTINCT c.id) FILTER (WHERE c.reservation_category = 'SC'
                       AND csd.verification_status = 'verified' AND e.event_status = 'effective'
                       AND v.valid_to IS NULL AND vsd.verification_status = 'verified')::int AS sc_count,
                   count(DISTINCT c.id) FILTER (WHERE c.reservation_category = 'ST'
                       AND csd.verification_status = 'verified' AND e.event_status = 'effective'
                       AND v.valid_to IS NULL AND vsd.verification_status = 'verified')::int AS st_count,
                   count(DISTINCT c.id) FILTER (WHERE c.reservation_category = 'general'
                       AND csd.verification_status = 'verified' AND e.event_status = 'effective'
                       AND v.valid_to IS NULL AND vsd.verification_status = 'verified')::int AS general_count
            FROM states s
            JOIN source_documents ssd ON ssd.id = s.source_document_id
            LEFT JOIN parliamentary_constituencies c ON c.state_id = s.id
            LEFT JOIN source_documents csd ON csd.id = c.source_document_id
            LEFT JOIN constituency_versions v ON v.constituency_id = c.id AND v.valid_to IS NULL
            LEFT JOIN delimitation_events e ON e.id = v.delimitation_event_id AND e.event_status = 'effective'
            LEFT JOIN source_documents vsd ON vsd.id = v.source_document_id
            LEFT JOIN constituency_boundaries b ON b.constituency_version_id = v.id
            LEFT JOIN source_documents bsd ON bsd.id = b.source_document_id
            WHERE ssd.verification_status = 'verified'
            GROUP BY s.id
            ORDER BY s.territory_type, s.official_name
            """
        )
    ).mappings().all()
    states = [dict(row) for row in rows]
    return {
        "constituency_count": sum(row["constituency_count"] for row in states),
        "verified_boundary_count": sum(row["verified_boundary_count"] for row in states),
        "sc_count": sum(row["sc_count"] for row in states),
        "st_count": sum(row["st_count"] for row in states),
        "general_count": sum(row["general_count"] for row in states),
        "state_count": sum(row["territory_type"] == "state" for row in states),
        "union_territory_count": sum(row["territory_type"] == "union_territory" for row in states),
        "baseline_expected": 543,
        "baseline_status": "unreconciled",
        "states": states,
    }


@app.get("/api/v1/constituencies")
def constituencies(
    db: Annotated[Session, Depends(get_db)],
    q: str | None = None,
    state: str | None = None,
    district: str | None = None,
    reservation: str | None = Query(default=None, pattern="^(general|SC|ST)$"),
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> dict:
    params = {"limit": page_size, "offset": (page - 1) * page_size}
    conditions = [
        "e.event_status = 'effective'",
        "v.valid_to IS NULL",
        "sd.verification_status = 'verified'",
        "csd.verification_status = 'verified'",
        "ssd.verification_status = 'verified'",
    ]
    if q:
        conditions.append("(c.official_name ILIKE :q OR c.constituency_number::text = :exact_number)")
        params.update(q=f"%{q}%", exact_number=q)
    if state:
        conditions.append("(s.official_code = :state OR s.official_name = :state)")
        params["state"] = state
    if district:
        conditions.append(
            """
            EXISTS (
                SELECT 1
                FROM constituency_districts cd
                JOIN districts district_record ON district_record.id = cd.district_id
                WHERE cd.constituency_version_id = v.id
                  AND district_record.official_name ILIKE :district
            )
            """
        )
        params["district"] = f"%{district.strip()}%"
    if reservation:
        conditions.append("c.reservation_category = :reservation")
        params["reservation"] = reservation
    where_clause = " AND ".join(conditions)
    base = f"""
        FROM parliamentary_constituencies c
        JOIN states s ON s.id = c.state_id
        JOIN source_documents ssd ON ssd.id = s.source_document_id
        JOIN constituency_versions v ON v.constituency_id = c.id
        JOIN delimitation_events e ON e.id = v.delimitation_event_id
        JOIN source_documents sd ON sd.id = v.source_document_id
        JOIN source_documents csd ON csd.id = c.source_document_id
        LEFT JOIN constituency_boundaries b ON b.constituency_version_id = v.id
        WHERE {where_clause}
    """
    total = db.execute(text(f"SELECT count(DISTINCT c.id) {base}"), params).scalar_one()
    rows = db.execute(
        text(
            f"""
            SELECT DISTINCT c.id, s.official_code AS state_code, s.official_name AS state_name,
                   c.official_name, c.constituency_number, c.reservation_category,
                   v.id AS version_id, v.valid_from, b.area_sq_km, sd.original_url AS source_url
            {base}
            ORDER BY s.official_name, c.constituency_number
            LIMIT :limit OFFSET :offset
            """
        ),
        params,
    ).mappings().all()
    return {"items": [dict(row) for row in rows], "total": total, "page": page, "page_size": page_size}


@app.get("/api/v1/constituencies/{constituency_id}")
def constituency_detail(constituency_id: UUID, db: Annotated[Session, Depends(get_db)]) -> dict:
    row = db.execute(
        text(
            """
            SELECT c.id, s.official_code AS state_code, s.official_name AS state_name,
                   c.official_name, c.constituency_number, c.reservation_category,
                   c.source_identifier, v.id AS version_id, v.valid_from, v.valid_to,
                   b.area_sq_km, d.title AS delimitation_event, d.legal_reference,
                   d.event_status, sd.original_url AS source_url, sd.data_version
            FROM parliamentary_constituencies c
            JOIN states s ON s.id = c.state_id
            JOIN source_documents ssd ON ssd.id = s.source_document_id
            JOIN source_documents csd ON csd.id = c.source_document_id
            JOIN constituency_versions v ON v.constituency_id = c.id
            JOIN delimitation_events d ON d.id = v.delimitation_event_id
            JOIN source_documents sd ON sd.id = v.source_document_id
            LEFT JOIN constituency_boundaries b ON b.constituency_version_id = v.id
            WHERE c.id = :id AND d.event_status = 'effective'
              AND v.valid_to IS NULL
              AND sd.verification_status = 'verified'
              AND ssd.verification_status = 'verified'
              AND csd.verification_status = 'verified'
            ORDER BY v.valid_from DESC NULLS LAST
            LIMIT 1
            """
        ),
        {"id": constituency_id},
    ).mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail="No verified effective constituency found")
    result = dict(row)
    result["districts"] = db.execute(
        text(
            """
            SELECT d.official_name FROM constituency_districts cd
            JOIN districts d ON d.id = cd.district_id
            WHERE cd.constituency_version_id = :version_id ORDER BY d.official_name
            """
        ),
        {"version_id": result["version_id"]},
    ).scalars().all()
    result["assembly_constituencies"] = db.execute(
        text(
            """
            SELECT a.official_name, a.constituency_number, a.reservation_category
            FROM constituency_assembly_segments x
            JOIN assembly_constituencies a ON a.id = x.assembly_constituency_id
            WHERE x.constituency_version_id = :version_id ORDER BY a.constituency_number NULLS LAST
            """
        ),
        {"version_id": result["version_id"]},
    ).mappings().all()
    return result


@app.get("/api/v1/constituencies/{constituency_id}/versions")
def constituency_versions(constituency_id: UUID, db: Annotated[Session, Depends(get_db)]) -> list[dict]:
    rows = db.execute(
        text(
            """
            SELECT v.id AS version_id, v.official_name, v.constituency_number, v.reservation_category,
                   v.valid_from, v.valid_to, e.title AS event_title, e.event_status,
                   e.publication_date, e.effective_date, e.legal_reference,
                   (b.id IS NOT NULL) AS has_boundary
            FROM constituency_versions v
            JOIN parliamentary_constituencies c ON c.id = v.constituency_id
            JOIN delimitation_events e ON e.id = v.delimitation_event_id
            JOIN source_documents csd ON csd.id = c.source_document_id
            JOIN source_documents vsd ON vsd.id = v.source_document_id
            LEFT JOIN constituency_boundaries b ON b.constituency_version_id = v.id
            LEFT JOIN source_documents bsd ON bsd.id = b.source_document_id
            WHERE v.constituency_id = :id
              AND csd.verification_status = 'verified'
              AND vsd.verification_status = 'verified'
              AND (b.id IS NULL OR bsd.verification_status = 'verified')
            ORDER BY v.valid_from DESC NULLS LAST, e.publication_date DESC NULLS LAST
            """
        ),
        {"id": constituency_id},
    ).mappings().all()
    return [dict(row) for row in rows]


@app.get("/api/v1/boundaries")
def boundaries(db: Annotated[Session, Depends(get_db)]) -> dict:
    rows = db.execute(
        text(
            """
            SELECT c.id, c.official_name, c.constituency_number, c.reservation_category,
                   s.official_name AS state_name, ST_AsGeoJSON(b.geom)::json AS geometry
            FROM constituency_boundaries b
            JOIN constituency_versions v ON v.id = b.constituency_version_id
            JOIN parliamentary_constituencies c ON c.id = v.constituency_id
            JOIN states s ON s.id = c.state_id
            JOIN source_documents ssd ON ssd.id = s.source_document_id
            JOIN delimitation_events e ON e.id = v.delimitation_event_id
            JOIN source_documents sd ON sd.id = b.source_document_id
            JOIN source_documents vsd ON vsd.id = v.source_document_id
            JOIN source_documents csd ON csd.id = c.source_document_id
            WHERE e.event_status = 'effective' AND v.valid_to IS NULL
              AND sd.verification_status = 'verified'
              AND vsd.verification_status = 'verified'
              AND csd.verification_status = 'verified'
              AND ssd.verification_status = 'verified'
            ORDER BY s.official_name, c.constituency_number
            """
        )
    ).mappings().all()
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "id": str(row["id"]),
                "geometry": row["geometry"],
                "properties": {
                    "name": row["official_name"],
                    "number": row["constituency_number"],
                    "reservation": row["reservation_category"],
                    "state": row["state_name"],
                },
            }
            for row in rows
        ],
    }


@app.get("/api/v1/boundary-versions")
def boundary_versions(
    db: Annotated[Session, Depends(get_db)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> dict:
    params = {"limit": page_size, "offset": (page - 1) * page_size}
    total = db.execute(
        text(
            """
            SELECT count(*)
            FROM constituency_boundaries b
            JOIN constituency_versions v ON v.id = b.constituency_version_id
            JOIN parliamentary_constituencies c ON c.id = v.constituency_id
            JOIN states s ON s.id = c.state_id
            JOIN source_documents vsd ON vsd.id = v.source_document_id
            JOIN source_documents bsd ON bsd.id = b.source_document_id
            JOIN source_documents csd ON csd.id = c.source_document_id
            JOIN source_documents ssd ON ssd.id = s.source_document_id
            WHERE vsd.verification_status = 'verified'
              AND bsd.verification_status = 'verified'
              AND csd.verification_status = 'verified'
              AND ssd.verification_status = 'verified'
            """
        )
    ).scalar_one()
    rows = db.execute(
        text(
            """
            SELECT b.id AS boundary_id, c.id AS constituency_id, s.official_name AS state_name,
                   c.official_name, v.official_name AS version_name, v.constituency_number,
                   v.reservation_category, v.valid_from, v.valid_to,
                   e.title AS event_title, e.event_status, e.publication_date, e.effective_date,
                   e.legal_reference, sd.original_url AS source_url, sd.data_version
            FROM constituency_boundaries b
            JOIN constituency_versions v ON v.id = b.constituency_version_id
            JOIN parliamentary_constituencies c ON c.id = v.constituency_id
            JOIN states s ON s.id = c.state_id
            JOIN source_documents ssd ON ssd.id = s.source_document_id
            JOIN delimitation_events e ON e.id = v.delimitation_event_id
            JOIN source_documents vsd ON vsd.id = v.source_document_id
            JOIN source_documents bsd ON bsd.id = b.source_document_id
            JOIN source_documents csd ON csd.id = c.source_document_id
            JOIN source_documents sd ON sd.id = b.source_document_id
            WHERE vsd.verification_status = 'verified'
              AND bsd.verification_status = 'verified'
              AND csd.verification_status = 'verified'
              AND ssd.verification_status = 'verified'
            ORDER BY e.effective_date DESC NULLS LAST, e.publication_date DESC NULLS LAST,
                     s.official_name, v.constituency_number
            LIMIT :limit OFFSET :offset
            """
        ),
        params,
    ).mappings().all()
    return {"items": [dict(row) for row in rows], "total": total, "page": page, "page_size": page_size}


@app.get("/api/v1/boundaries/compare")
def compare_boundaries(
    db: Annotated[Session, Depends(get_db)],
    old_boundary_id: UUID,
    new_boundary_id: UUID,
) -> dict:
    rows = db.execute(
        text(
            """
            WITH pair AS (
                SELECT old_b.id AS old_id, new_b.id AS new_id,
                       old_c.official_name AS old_name, new_c.official_name AS new_name,
                       old_c.constituency_number AS old_number, new_c.constituency_number AS new_number,
                       old_e.event_status AS old_status, new_e.event_status AS new_status,
                       old_b.geom AS old_geom, new_b.geom AS new_geom
                FROM constituency_boundaries old_b
                JOIN constituency_versions old_v ON old_v.id = old_b.constituency_version_id
                JOIN parliamentary_constituencies old_c ON old_c.id = old_v.constituency_id
                JOIN states old_s ON old_s.id = old_c.state_id
                JOIN delimitation_events old_e ON old_e.id = old_v.delimitation_event_id
                JOIN source_documents old_vsd ON old_vsd.id = old_v.source_document_id
                JOIN source_documents old_bsd ON old_bsd.id = old_b.source_document_id
                JOIN source_documents old_csd ON old_csd.id = old_c.source_document_id
                JOIN source_documents old_ssd ON old_ssd.id = old_s.source_document_id
                JOIN constituency_boundaries new_b ON new_b.id = :new_id
                JOIN constituency_versions new_v ON new_v.id = new_b.constituency_version_id
                JOIN parliamentary_constituencies new_c ON new_c.id = new_v.constituency_id
                JOIN states new_s ON new_s.id = new_c.state_id
                JOIN delimitation_events new_e ON new_e.id = new_v.delimitation_event_id
                JOIN source_documents new_vsd ON new_vsd.id = new_v.source_document_id
                JOIN source_documents new_bsd ON new_bsd.id = new_b.source_document_id
                JOIN source_documents new_csd ON new_csd.id = new_c.source_document_id
                JOIN source_documents new_ssd ON new_ssd.id = new_s.source_document_id
                WHERE old_b.id = :old_id
                  AND old_vsd.verification_status = 'verified'
                  AND old_bsd.verification_status = 'verified'
                  AND old_csd.verification_status = 'verified'
                  AND old_ssd.verification_status = 'verified'
                  AND new_vsd.verification_status = 'verified'
                  AND new_bsd.verification_status = 'verified'
                  AND new_csd.verification_status = 'verified'
                  AND new_ssd.verification_status = 'verified'
            )
            SELECT old_id, new_id, old_name, new_name, old_number, new_number, old_status, new_status,
                   ST_AsGeoJSON(old_geom)::json AS old_geom,
                   ST_AsGeoJSON(new_geom)::json AS new_geom,
                   ST_AsGeoJSON(ST_Multi(ST_CollectionExtract(ST_Difference(new_geom, old_geom), 3)))::json AS added_geom,
                   ST_AsGeoJSON(ST_Multi(ST_CollectionExtract(ST_Difference(old_geom, new_geom), 3)))::json AS removed_geom
            FROM pair
            """
        ),
        {"old_id": old_boundary_id, "new_id": new_boundary_id},
    ).mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail="Two verified boundary versions were not found")
    features = []
    for key, label, geom_key in (
        ("old_boundary", "Old boundary", "old_geom"),
        ("new_boundary", "New boundary", "new_geom"),
        ("added", "Newly included area", "added_geom"),
        ("removed", "Removed area", "removed_geom"),
    ):
        geometry = row[geom_key]
        if geometry and geometry.get("coordinates"):
            features.append(
                {
                    "type": "Feature",
                    "id": str(row["old_id"] if key in {"old_boundary", "removed"} else row["new_id"]),
                    "geometry": geometry,
                    "properties": {"change": key, "label": label},
                }
            )
    return {
        "type": "FeatureCollection",
        "features": features,
        "comparison": {
            "old_boundary_id": str(row["old_id"]),
            "new_boundary_id": str(row["new_id"]),
            "old_name": row["old_name"],
            "new_name": row["new_name"],
            "old_number": row["old_number"],
            "new_number": row["new_number"],
            "old_status": row["old_status"],
            "new_status": row["new_status"],
            "method": "PostGIS polygon difference in EPSG:4326; areas are not calculated",
        },
    }


@app.get("/api/v1/sources")
def sources() -> dict:
    path = Path(settings.source_inventory_path)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=503, detail="Source inventory is unavailable") from exc


@app.get("/api/v1/exports/constituencies.csv")
def export_constituencies(db: Annotated[Session, Depends(get_db)]) -> Response:
    rows = db.execute(
        text(
            """
            SELECT c.official_name, c.constituency_number, s.official_code AS state_code,
                   s.official_name AS state_name, c.reservation_category, v.valid_from,
                   sd.original_url AS source_url, sd.data_version
            FROM parliamentary_constituencies c
            JOIN states s ON s.id = c.state_id
            JOIN constituency_versions v ON v.constituency_id = c.id
            JOIN delimitation_events e ON e.id = v.delimitation_event_id AND e.event_status = 'effective'
            JOIN source_documents vsd ON vsd.id = v.source_document_id AND vsd.verification_status = 'verified'
            JOIN source_documents sd ON sd.id = v.source_document_id AND sd.verification_status = 'verified'
            JOIN source_documents csd ON csd.id = c.source_document_id AND csd.verification_status = 'verified'
            WHERE v.valid_to IS NULL
            ORDER BY s.official_name, c.constituency_number
            """
        )
    ).mappings().all()
    fields = [
        "official_name", "constituency_number", "state_code", "state_name",
        "reservation_category", "valid_from", "source_url", "data_version",
    ]
    from io import StringIO

    output = StringIO()
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()
    for row in rows:
        writer.writerow({key: row[key] for key in fields})
    return Response(
        content=output.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="verified-constituencies.csv"'},
    )


@app.get("/api/v1/exports/boundaries.geojson")
def export_boundaries(db: Annotated[Session, Depends(get_db)]) -> Response:
    data = boundaries(db)
    return Response(
        content=json.dumps(data),
        media_type="application/geo+json",
        headers={"Content-Disposition": 'attachment; filename="verified-boundaries.geojson"'},
    )
