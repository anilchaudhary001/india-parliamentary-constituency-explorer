import csv
from dataclasses import dataclass
from pathlib import Path


REQUIRED_COLUMNS = {
    "official_name",
    "constituency_number",
    "state_code",
    "reservation_category",
}
RESERVATION_CATEGORIES = {"general", "SC", "ST"}
EXPECTED_NATIONAL_CONSTITUENCY_COUNT = 543


@dataclass(frozen=True)
class MasterRecord:
    official_name: str
    constituency_number: int
    state_code: str
    reservation_category: str


def parse_master_csv(path: Path) -> list[MasterRecord]:
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames is None:
            raise ValueError("CSV has no header row")
        missing = REQUIRED_COLUMNS - set(reader.fieldnames)
        if missing:
            raise ValueError(f"Missing required columns: {', '.join(sorted(missing))}")
        records: list[MasterRecord] = []
        seen: set[tuple[str, int]] = set()
        for line_number, row in enumerate(reader, start=2):
            name = (row.get("official_name") or "").strip()
            state = (row.get("state_code") or "").strip()
            reservation = (row.get("reservation_category") or "").strip()
            number_value = (row.get("constituency_number") or "").strip()
            if not name or not state:
                raise ValueError(f"Line {line_number}: official_name and state_code are required")
            try:
                number = int(number_value)
            except ValueError as exc:
                raise ValueError(f"Line {line_number}: constituency_number must be an integer") from exc
            if number < 1:
                raise ValueError(f"Line {line_number}: constituency_number must be positive")
            if reservation not in RESERVATION_CATEGORIES:
                raise ValueError(f"Line {line_number}: unsupported reservation_category {reservation!r}")
            key = (state, number)
            if key in seen:
                raise ValueError(f"Line {line_number}: duplicate constituency number {number} in {state}")
            seen.add(key)
            records.append(MasterRecord(name, number, state, reservation))
    return records


def validate_national_baseline(record_count: int) -> None:
    if record_count != EXPECTED_NATIONAL_CONSTITUENCY_COUNT:
        raise ValueError(
            f"National master list must contain {EXPECTED_NATIONAL_CONSTITUENCY_COUNT} records "
            f"before import; found {record_count}"
        )
