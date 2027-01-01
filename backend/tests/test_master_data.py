import tempfile
import unittest
from pathlib import Path

from app.master_data import parse_master_csv, validate_national_baseline


class MasterCsvTests(unittest.TestCase):
    def parse(self, content: str):
        temporary = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="", delete=False)
        try:
            temporary.write(content)
            temporary.close()
            return parse_master_csv(Path(temporary.name))
        finally:
            Path(temporary.name).unlink(missing_ok=True)

    def test_parses_required_fields_without_inventing_values(self):
        records = self.parse(
            "official_name,constituency_number,state_code,reservation_category\n"
            "Example Official Name,1,XX,SC\n"
        )
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].official_name, "Example Official Name")
        self.assertEqual(records[0].reservation_category, "SC")

    def test_rejects_duplicate_numbers_in_same_state(self):
        with self.assertRaisesRegex(ValueError, "duplicate constituency number"):
            self.parse(
                "official_name,constituency_number,state_code,reservation_category\n"
                "First,1,XX,general\nSecond,1,XX,ST\n"
            )

    def test_rejects_unknown_reservation_category(self):
        with self.assertRaisesRegex(ValueError, "unsupported reservation_category"):
            self.parse(
                "official_name,constituency_number,state_code,reservation_category\n"
                "Example,1,XX,unknown\n"
            )

    def test_rejects_missing_required_columns(self):
        with self.assertRaisesRegex(ValueError, "Missing required columns"):
            self.parse("official_name,state_code\nExample,XX\n")

    def test_rejects_incomplete_national_baseline(self):
        with self.assertRaisesRegex(ValueError, "must contain 543 records"):
            validate_national_baseline(542)

    def test_accepts_expected_national_baseline_count(self):
        validate_national_baseline(543)


if __name__ == "__main__":
    unittest.main()
