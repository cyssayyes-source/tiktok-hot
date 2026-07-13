import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
CRAWLER_DIR = BACKEND_DIR.parent / "crawler"
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(CRAWLER_DIR))

from security import create_access_token, decode_access_token, hash_password, verify_password


class SecurityTests(unittest.TestCase):
    def test_password_hash_round_trip(self):
        password = "a-production-password"
        password_hash = hash_password(password)
        self.assertNotEqual(password, password_hash)
        self.assertTrue(verify_password(password, password_hash))
        self.assertFalse(verify_password("wrong-password", password_hash))

    def test_access_token_contains_workspace_scope(self):
        token = create_access_token("user-1", "workspace-1")
        payload = decode_access_token(token)
        self.assertEqual(payload["sub"], "user-1")
        self.assertEqual(payload["workspace_id"], "workspace-1")
        self.assertEqual(payload["type"], "access")


if __name__ == "__main__":
    unittest.main()
