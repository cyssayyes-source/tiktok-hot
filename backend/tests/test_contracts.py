import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch


BACKEND_DIR = Path(__file__).resolve().parents[1]
CRAWLER_DIR = BACKEND_DIR.parent / "crawler"
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(CRAWLER_DIR))

from api.scraper import ScrapeRequest
from api.analytics import opportunities
from governance import proxy_key_for, target_url_for
from jobs import _clean_process_error, _parse_saved_count
from migrations import MIGRATIONS
from telemetry import ScrapeTelemetry
from saas_db import (
    accept_workspace_invitation,
    create_workspace_invitation,
    get_market_trends,
    get_workspace_invitation,
    get_workspace_role,
    list_workspace_members,
    update_workspace_member_role,
)
from pydantic import ValidationError


class ScrapeContractTests(unittest.TestCase):
    def test_region_is_normalized(self):
        request = ScrapeRequest(region="us", count=1)
        self.assertEqual(request.region, "US")

    def test_search_requires_keyword(self):
        with self.assertRaises(ValidationError):
            ScrapeRequest(mode="search", region="US", count=1)

    def test_saved_count_supports_both_crawler_log_formats(self):
        self.assertEqual(_parse_saved_count("Saved 7/10 videos to database"), 7)
        self.assertEqual(_parse_saved_count("Trending scrape complete: 7 videos saved from US"), 7)
        self.assertIsNone(_parse_saved_count("No video data extracted"))

    def test_process_errors_are_reduced_to_actionable_line(self):
        error = "\\x1b[31mTraceback (most recent call last):\\x1b[0m\nRuntimeError: No video data extracted from TikTok"
        self.assertEqual(_clean_process_error(error), "RuntimeError: No video data extracted from TikTok")

    def test_governance_keys_do_not_expose_proxy_secret(self):
        key = proxy_key_for("http://user:secret@proxy.example:8080")
        self.assertTrue(key.startswith("proxy:"))
        self.assertNotIn("secret", key)

    def test_target_url_is_stable_across_workspaces(self):
        self.assertEqual(
            target_url_for("search", "us", "  kitchen tools "),
            "https://www.tiktok.com/search?q=kitchen+tools&t=video&lang=en&region=US",
        )

    def test_telemetry_separates_forbidden_from_ip_ban(self):
        telemetry = ScrapeTelemetry("https://www.tiktok.com/tag/trending", proxy="proxy:8080")
        telemetry.observe_response(403, "https://www.tiktok.com/api/item_list")
        telemetry.observe_response(451, "https://www.tiktok.com/api/item_list")
        telemetry.observe_response(200, "https://www.tiktok.com/captcha/verify")
        telemetry.mark_proxy_failure()

        self.assertIn("http_403", telemetry.signals)
        self.assertIn("ip_ban", telemetry.signals)
        self.assertEqual(telemetry.challenge_hits, 1)
        self.assertEqual(telemetry.ip_ban_hits, 1)
        self.assertEqual(telemetry.proxy_failure_hits, 1)


class AnalyticsContractTests(unittest.TestCase):
    @patch("api.analytics.get_opportunities")
    def test_opportunities_accepts_and_normalizes_category(self, get_opportunities_mock):
        get_opportunities_mock.return_value = []

        response = opportunities(limit=10, category="  beauty  ")

        get_opportunities_mock.assert_called_once_with(10, "beauty")
        self.assertEqual(response, {"items": [], "category": "beauty"})

    @patch("saas_db.connection")
    def test_market_trends_groups_latest_snapshot_per_time_bucket(self, connection_mock):
        cursor = MagicMock()
        cursor.fetchall.return_value = [{"date": "2026-W28", "plays": 10, "likes": 2, "videos": 1}]
        connection = MagicMock()
        connection.cursor.return_value.__enter__.return_value = cursor
        connection_mock.return_value.__enter__.return_value = connection

        result = get_market_trends(granularity="week")

        self.assertEqual(result, [{"date": "2026-W28", "plays": 10, "likes": 2, "videos": 1}])
        query = cursor.execute.call_args.args[0]
        self.assertIn("PARTITION BY vm.video_id, date_trunc(%s, vm.captured_at)", query)
        self.assertIn("GROUP BY bucket", query)
        self.assertNotIn("GROUP BY TO_CHAR(captured_at", query)
        self.assertEqual(cursor.execute.call_args.args[1][:2], ("week", "week"))

    def test_workspace_invitation_migration_has_pending_email_uniqueness(self):
        migration = MIGRATIONS[7]
        self.assertIn("CREATE TABLE IF NOT EXISTS workspace_invitations", migration)
        self.assertIn("LOWER(email)", migration)
        self.assertIn("WHERE accepted_at IS NULL", migration)

    def test_scrape_governance_migration_has_global_coordination_tables(self):
        migration = MIGRATIONS[8]
        for table in (
            "scrape_access_leases",
            "scrape_circuit_breakers",
            "scrape_target_cache",
            "scrape_budget_usage",
            "scrape_upstream_events",
        ):
            self.assertIn(f"CREATE TABLE IF NOT EXISTS {table}", migration)

    def test_legacy_analysis_tables_are_versioned(self):
        migration = MIGRATIONS[9]
        for table in ("comments", "trends", "benchmark_accounts", "category_keywords"):
            self.assertIn(f"CREATE TABLE IF NOT EXISTS {table}", migration)

    @patch("saas_db.connection")
    def test_workspace_role_query_is_scoped_to_workspace(self, connection_mock):
        cursor = MagicMock()
        cursor.fetchone.return_value = {"role": "member"}
        connection = MagicMock()
        connection.cursor.return_value.__enter__.return_value = cursor
        connection_mock.return_value.__enter__.return_value = connection

        self.assertEqual(get_workspace_role("user-1", "workspace-1"), "member")
        self.assertIn("user_id=%s AND workspace_id=%s", cursor.execute.call_args.args[0])
        self.assertEqual(cursor.execute.call_args.args[1], ("user-1", "workspace-1"))

    def test_workspace_role_validation_is_shared_by_mutations(self):
        with self.assertRaises(ValueError):
            create_workspace_invitation("workspace-1", "user-1", "a@example.com", "owner", "hash", None)
        with self.assertRaises(ValueError):
            update_workspace_member_role("workspace-1", "user-1", "owner")

    @patch("saas_db.connection")
    def test_workspace_membership_helpers_use_workspace_predicates(self, connection_mock):
        cursor = MagicMock()
        cursor.fetchall.return_value = []
        connection = MagicMock()
        connection.cursor.return_value.__enter__.return_value = cursor
        connection_mock.return_value.__enter__.return_value = connection

        self.assertEqual(list_workspace_members("workspace-1"), [])
        query = cursor.execute.call_args.args[0]
        self.assertIn("WHERE wm.workspace_id=%s", query)

    @patch("saas_db.connection")
    def test_invitation_lookup_returns_empty_for_blank_token(self, connection_mock):
        self.assertIsNone(get_workspace_invitation("   "))
        connection_mock.assert_not_called()


if __name__ == "__main__":
    unittest.main()
