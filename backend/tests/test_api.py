import unittest
from pathlib import Path
from unittest.mock import patch

from app import main


class ApiSourceTests(unittest.TestCase):
    def test_health_reports_service_status(self):
        self.assertEqual(main.health(), {"status": "ok"})

    def test_sources_exposes_acquisition_gaps(self):
        inventory = Path(__file__).resolve().parents[2] / "data" / "source-inventory.json"
        with patch.object(main.settings, "source_inventory_path", str(inventory)):
            result = main.sources()
        self.assertTrue(result["sources"])
        self.assertTrue(result["gaps"])
        self.assertTrue(all(source["verificationStatus"] == "unverified" for source in result["sources"]))


if __name__ == "__main__":
    unittest.main()
