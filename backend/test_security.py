import os
import unittest
from unittest.mock import patch
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from security import require_operator, allowed_origins

class SecurityTests(unittest.TestCase):
    def test_missing_configuration_fails_closed(self):
        with patch.dict(os.environ, {"DASHBOARD_API_KEY": ""}):
            with self.assertRaises(HTTPException) as failure:
                require_operator(None)
            self.assertEqual(failure.exception.status_code, 503)

    def test_valid_and_invalid_credentials(self):
        key = "test-only-key-" + "x" * 32
        with patch.dict(os.environ, {"DASHBOARD_API_KEY": key}):
            for credentials in (None, HTTPAuthorizationCredentials(scheme="Bearer", credentials="invalid")):
                with self.assertRaises(HTTPException) as failure:
                    require_operator(credentials)
                self.assertEqual(failure.exception.status_code, 401)
            self.assertIsNone(require_operator(HTTPAuthorizationCredentials(scheme="Bearer", credentials=key)))

    def test_cors_is_explicit(self):
        with patch.dict(os.environ, {"ALLOWED_ORIGINS": "*"}):
            with self.assertRaises(RuntimeError):
                allowed_origins()
        with patch.dict(os.environ, {"ALLOWED_ORIGINS": "https://app.example.com"}):
            self.assertEqual(allowed_origins(), ["https://app.example.com"])

if __name__ == '__main__':
    unittest.main()
