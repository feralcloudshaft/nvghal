# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import unittest

from ktr_dashboard.telegram_verification import classify_telegram_error, discover_supergroup_chat_ids, verify_telegram_settings


class TelegramVerificationTests(unittest.TestCase):
    def test_classifies_token_error_without_raw_provider_text(self) -> None:
        self.assertEqual(classify_telegram_error(404), "token_invalid_or_revoked")
        self.assertEqual(classify_telegram_error(400, "Bad Request: chat not found"), "chat_id_not_found")
        self.assertEqual(classify_telegram_error(403), "bot_lacks_group_access")

    def test_verifies_supergroup_after_token_check(self) -> None:
        calls: list[str] = []

        def request(token: str, method: str, parameters: dict[str, str], timeout: float) -> dict[str, object]:
            calls.append(method)
            if method == "getMe":
                return {"ok": True, "result": {}}
            self.assertEqual(parameters, {"chat_id": "-100123"})
            return {"ok": True, "result": {"type": "supergroup"}}

        result = verify_telegram_settings("not-displayed", "-100123", request=request)

        self.assertEqual(calls, ["getMe", "getChat"])
        self.assertEqual(result["status"], "verified")
        self.assertTrue(result["controls"]["outbound_message_sent"] is False)

    def test_does_not_check_chat_when_token_is_invalid(self) -> None:
        calls: list[str] = []

        def request(token: str, method: str, parameters: dict[str, str], timeout: float) -> dict[str, object]:
            calls.append(method)
            return {"ok": False, "http_status": 404, "category": "token_invalid_or_revoked"}

        result = verify_telegram_settings("not-displayed", "-100123", request=request)

        self.assertEqual(calls, ["getMe"])
        self.assertEqual(result["token_status"], "not_valid")
        self.assertEqual(result["chat_status"], "not_checked")

    def test_discovers_supergroup_received_by_the_bot(self) -> None:
        def request(token: str, method: str, parameters: dict[str, str], timeout: float) -> dict[str, object]:
            if method == "getMe":
                return {"ok": True, "result": {}}
            self.assertEqual(method, "getUpdates")
            return {
                "ok": True,
                "result": [
                    {"message": {"chat": {"id": -100101, "type": "supergroup"}}},
                    {"message": {"chat": {"id": -100101, "type": "supergroup"}}},
                ],
            }

        result = discover_supergroup_chat_ids("not-displayed", "-100999", request=request)

        self.assertEqual(result["status"], "discovered")
        self.assertEqual(result["discovered_supergroup_ids"], ["-100101"])
        self.assertFalse(result["configured_chat_id_matches"])
