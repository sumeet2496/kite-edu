import json
import os
import unittest
from unittest.mock import patch

from kite import supabase


class SupabaseAdapter(unittest.TestCase):
    class Response:
        def __init__(self, value):
            self.value = json.dumps(value).encode()

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return self.value

    def test_configuration_error_names_missing_values_without_echoing_secrets(self):
        with patch.dict(os.environ, {"SUPABASE_URL": "", "SUPABASE_PUBLISHABLE_KEY": "",
                                     "SUPABASE_SECRET_KEY": ""}, clear=False):
            with self.assertRaisesRegex(supabase.SupabaseError, "SUPABASE_URL"):
                supabase.require_config(require_secret=True)

    def test_configuration_rejects_non_tls_remote_and_lookalike_local_hosts(self):
        for url in ("http://localhost.attacker.test", "http://192.168.1.2",
                    "https://user:pass@kite-test.supabase.co", "https://kite-test.supabase.co/path"):
            with self.subTest(url=url), patch.dict(os.environ, {
                "SUPABASE_URL": url, "SUPABASE_PUBLISHABLE_KEY": "test-key",
            }):
                self.assertFalse(supabase.configured())

    def test_service_key_is_sent_as_api_key_not_bearer_token(self):
        captured = {}

        def open_request(request, timeout):
            captured["request"] = request
            captured["timeout"] = timeout
            return self.Response({})

        values = {
            "SUPABASE_URL": "https://kite-test.supabase.co",
            "SUPABASE_PUBLISHABLE_KEY": "test-publishable-key",
            "SUPABASE_SECRET_KEY": "test-server-secret",
        }
        with patch.dict(os.environ, values), patch("urllib.request.urlopen", side_effect=open_request):
            supabase.upsert_student_profile("user-uuid", {"class_level": 12})
        request = captured["request"]
        self.assertEqual(request.get_header("Apikey"), "test-server-secret")
        self.assertIsNone(request.get_header("Authorization"))
        self.assertIn("on_conflict=user_id", request.full_url)
        self.assertEqual(captured["timeout"], 15)


if __name__ == "__main__":
    unittest.main()
