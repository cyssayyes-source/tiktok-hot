import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
CRAWLER_DIR = BACKEND_DIR.parent / "crawler"
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(CRAWLER_DIR))

from api.scraper import ScrapeRequest
from pydantic import ValidationError


class ScrapeContractTests(unittest.TestCase):
    def test_region_is_normalized(self):
        request = ScrapeRequest(region="us", count=1)
        self.assertEqual(request.region, "US")

    def test_search_requires_keyword(self):
        with self.assertRaises(ValidationError):
            ScrapeRequest(mode="search", region="US", count=1)


if __name__ == "__main__":
    unittest.main()
