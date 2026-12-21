import os
import unittest
from unittest.mock import patch

import server


class InspectPythonCodeTests(unittest.TestCase):
    def test_valid_python(self):
        result = server.inspect_python_code("import os\nclass Demo:\n    def run(self): pass\n")
        self.assertTrue(result["valid"])
        self.assertIn("Demo", result["classes"])
        self.assertIn("run", result["functions"])
        self.assertIn("os", result["imports"])

    def test_invalid_python_reports_syntax_error(self):
        result = server.inspect_python_code("def broken(:\n    pass")
        self.assertFalse(result["valid"])
        self.assertIsNotNone(result["line"])


class ApprovalTokenTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(
            os.environ,
            {"DEVTOOLS_APPROVAL_SECRET": "test-secret-value-that-is-long-enough-123"},
        )
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_token_round_trip(self):
        data = {"proposal_id": "ABC123", "expires_at": 4_000_000_000}
        token = server._make_approval_token(data)
        self.assertEqual(server._read_approval_token(token), data)

    def test_tampered_token_is_rejected(self):
        token = server._make_approval_token(
            {"proposal_id": "ABC123", "expires_at": 4_000_000_000}
        )
        with self.assertRaises(ValueError):
            server._read_approval_token(token + "tampered")

    def test_expired_token_is_rejected(self):
        token = server._make_approval_token(
            {"proposal_id": "OLD", "expires_at": 1}
        )
        with self.assertRaisesRegex(ValueError, "expired"):
            server._read_approval_token(token)


class RepositoryAllowlistTests(unittest.TestCase):
    def test_only_allowlisted_repository_is_accepted(self):
        with patch.dict(os.environ, {"GITHUB_ALLOWED_REPOS": "owner/allowed"}):
            server._validate_target("owner/allowed", "src/main.py")
            with self.assertRaisesRegex(ValueError, "not in"):
                server._validate_target("owner/other", "src/main.py")

    def test_path_traversal_is_rejected(self):
        with patch.dict(os.environ, {"GITHUB_ALLOWED_REPOS": "owner/allowed"}):
            with self.assertRaisesRegex(ValueError, "path"):
                server._validate_target("owner/allowed", "../secrets.txt")


if __name__ == "__main__":
    unittest.main()
