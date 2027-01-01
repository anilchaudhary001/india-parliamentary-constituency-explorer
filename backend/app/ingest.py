import argparse
import hashlib
import json
from datetime import date
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import text

from app.database import SessionLocal
from app.master_data import parse_master_csv, validate_national_baseline


GRAPH_SYNC_QUERY = """
    MERGE (s:State {code: $state_code})
    SET s.official_name = $state_name
    MERGE (pc:ParliamentaryConstituency {id: $constituency_id})
    SET pc.official_name = $name,
        pc.number = $number,
        pc.reservation_category = $reservation
    MERGE (version:ConstituencyVersion {id: $version_id})
    SET version.official_name = $name,
        version.number = $number,
        version.reservation_category = $reservation,
        version.valid_from = $effective_date,
        version.status = 'effective'
    MERGE (s)-[:REPRESENTS]->(pc)
    MERGE (pc)-[:HAS_VERSION]->(version)
    RETURN version
"""


def import_master(
    path: Path,
    source_document_id: str,
    event_title: str,
    legal_reference: str,
    effective_date: date,
) -> int:
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    with SessionLocal() as db:
        source = db.execute(
            text(
                """
                SELECT id FROM source_documents
                WHERE id = :id AND verification_status = 'verified'
                """
            ),
            {"id": source_document_id},
        ).scalar_one_or_none()
        if source is None:
            raise ValueError("Import requires an existing verified source document")
        job_id = db.execute(
            text(
                """
                INSERT INTO data_import_jobs
                    (source_document_id, file_name, file_sha256, status, records_read)
                VALUES (:source_id, :file_name, :digest, 'running', :count)
                RETURNING id
                """
            ),
            {
                "source_id": source,
                "file_name": path.name,
                "digest": digest,
                "count": 0,
            },
        ).scalar_one_or_none()
        db.commit()
        try:
            records = parse_master_csv(path)
            db.execute(
                text("UPDATE data_import_jobs SET records_read = :count WHERE id = :id"),
                {"count": len(records), "id": job_id},
            )
            db.commit()
            validate_national_baseline(len(records))
            with db.begin():
                db.execute(text('SET LOCAL search_path = ag_catalog, "$user", public'))
                event_id = db.execute(
                    text(
                        """
                        INSERT INTO delimitation_events
                            (title, legal_reference, event_status, effective_date, source_document_id)
                        VALUES (:title, :reference, 'effective', :effective_date, :source_id)
                        RETURNING id
                        """
                    ),
                    {
                        "title": event_title,
                        "reference": legal_reference,
                        "effective_date": effective_date,
                        "source_id": source,
                    },
                ).scalar_one()
                for record in records:
                    state_id = db.execute(
                        text("SELECT id, official_name FROM states WHERE official_code = :code"),
                        {"code": record.state_code},
                    ).mappings().first()
                    if state is None:
                        raise ValueError(f"Unknown state_code {record.state_code!r}; load verified state master first")
                    state_id = state["id"]
                    exists = db.execute(
                        text(
                            """
                            SELECT id FROM parliamentary_constituencies
                            WHERE state_id = :state_id AND constituency_number = :number
                            """
                        ),
                        {"state_id": state_id, "number": record.constituency_number},
                    ).scalar_one_or_none()
                    if exists is not None:
                        raise ValueError(
                            f"State {record.state_code} constituency {record.constituency_number} already exists; "
                            "imports never overwrite existing records"
                        )
                    stable_id = str(uuid5(NAMESPACE_URL, f"india-pc:{record.state_code}:{record.constituency_number}"))
                    constituency_id = db.execute(
                        text(
                            """
                            INSERT INTO parliamentary_constituencies
                                (id, state_id, official_name, constituency_number, reservation_category,
                                 source_document_id)
                            VALUES (:id, :state_id, :name, :number, :reservation, :source_id)
                            RETURNING id
                            """
                        ),
                        {
                            "id": stable_id,
                            "state_id": state_id,
                            "name": record.official_name,
                            "number": record.constituency_number,
                            "reservation": record.reservation_category,
                            "source_id": source,
                        },
                    ).scalar_one()
                    version_id = db.execute(
                        text(
                            """
                            INSERT INTO constituency_versions
                                (constituency_id, delimitation_event_id, official_name, constituency_number,
                                 reservation_category, valid_from, source_document_id)
                            VALUES (:constituency_id, :event_id, :name, :number, :reservation,
                                    :effective_date, :source_id)
                            RETURNING id
                            """
                        ),
                        {
                            "constituency_id": constituency_id,
                            "event_id": event_id,
                            "name": record.official_name,
                            "number": record.constituency_number,
                            "reservation": record.reservation_category,
                            "effective_date": effective_date,
                            "source_id": source,
                        },
                    ).scalar_one()
                    db.execute(
                        text(
                            """
                            SELECT * FROM ag_catalog.cypher(
                                'constituency_graph',
                                :query,
                                CAST(:params AS ag_catalog.agtype)
                            ) AS (result ag_catalog.agtype)
                            """
                        ),
                        {
                            "query": GRAPH_SYNC_QUERY,
                            "params": json.dumps(
                                {
                                    "state_code": record.state_code,
                                    "state_name": state["official_name"],
                                    "constituency_id": str(constituency_id),
                                    "version_id": str(version_id),
                                    "name": record.official_name,
                                    "number": record.constituency_number,
                                    "reservation": record.reservation_category,
                                    "effective_date": effective_date.isoformat(),
                                }
                            ),
                        },
                    )
                    db.execute(
                        text(
                            """
                            INSERT INTO data_validation_results
                                (import_job_id, severity, check_name, record_reference, details)
                            VALUES (:job_id, 'info', 'master_record_validated', :record_reference, :details)
                            """
                        ),
                        {
                            "job_id": job_id,
                            "record_reference": f"{record.state_code}:{record.constituency_number}",
                            "details": json.dumps({"version_id": str(version_id)}),
                        },
                    )
            db.execute(
                text(
                    """
                    UPDATE data_import_jobs
                    SET status = 'succeeded', records_read = :count, records_imported = :count, finished_at = now()
                    WHERE id = :id
                    """
                ),
                {"count": len(records), "id": job_id},
            )
            db.commit()
        except Exception as exc:
            db.rollback()
            db.execute(
                text(
                    """
                    UPDATE data_import_jobs
                    SET status = 'failed', error_summary = :error, finished_at = now()
                    WHERE id = :id
                    """
                ),
                {"error": str(exc)[:2000], "id": job_id},
            )
            db.execute(
                text(
                    """
                    INSERT INTO data_validation_results
                        (import_job_id, severity, check_name, details)
                    VALUES (:job_id, 'error', 'master_import_failed', :details)
                    """
                ),
                {"job_id": job_id, "details": json.dumps({"error": str(exc)[:2000]})},
            )
            db.commit()
            raise
    return len(records)


def main() -> None:
    parser = argparse.ArgumentParser(description="Import an official, verified constituency master CSV")
    parser.add_argument("csv_path", type=Path)
    parser.add_argument("--source-document-id", required=True)
    parser.add_argument("--event-title", required=True)
    parser.add_argument("--legal-reference", required=True)
    parser.add_argument("--effective-date", required=True, type=date.fromisoformat)
    args = parser.parse_args()
    count = import_master(
        args.csv_path,
        args.source_document_id,
        args.event_title,
        args.legal_reference,
        args.effective_date,
    )
    print(f"Imported {count} records from verified source {args.source_document_id}")


if __name__ == "__main__":
    main()
