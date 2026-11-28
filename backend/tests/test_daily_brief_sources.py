import json
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import Mock, patch

from app.services.daily_brief_sources import (
    JsonKnowledgePool, ProviderUnavailable, QwenRankingProvider, get_brief_providers,
)
from tests.test_daily_brief import material


class QwenRankingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.candidates = [material(i) for i in range(6)]
        self.provider = QwenRankingProvider("fixture-only")
        self.http = self.enterContext(patch("app.services.daily_brief_sources.http.client.HTTPSConnection"))
        self.connection = self.http.return_value
        self.response = self.connection.getresponse.return_value.__enter__.return_value
        self.response.status = 200

    def reply(self, content: str) -> None:
        self.response.read.return_value = json.dumps({
            "choices": [{"finish_reason": "stop", "message": {"content": content}}],
        }).encode()

    def test_ordered_json_and_request_contract(self) -> None:
        self.reply('{"selected_ids":["test-2","test-1"]}')
        self.assertEqual(self.provider.rank(self.candidates, timeout_seconds=1), ["test-2", "test-1"])
        self.http.assert_called_once_with("dashscope.aliyuncs.com", timeout=1)
        self.connection.request.assert_called_once()
        method, path, raw, headers = self.connection.request.call_args.args
        self.assertEqual((method, path), ("POST", "/compatible-mode/v1/chat/completions"))
        self.assertEqual(headers["Authorization"], "Bearer fixture-only")
        body = json.loads(raw)
        self.assertEqual(body["model"], "qwen-flash-2025-07-28")
        self.assertFalse(body["enable_thinking"])
        self.assertEqual(body["response_format"], {"type": "json_object"})
        sent = json.loads(body["messages"][1]["content"])
        self.assertEqual(set(sent[0]), {"id", "category", "title", "content"})
        self.assertEqual([row["id"] for row in sent], [item.id for item in self.candidates])
        self.connection.close.assert_called_once()

    def test_empty_result_is_valid(self) -> None:
        self.reply('{"selected_ids":[]}')
        self.assertEqual(self.provider.rank(self.candidates, timeout_seconds=1), [])

    def test_rejects_invalid_content(self) -> None:
        for value in (
            "{malformed", '{"selected_ids":["test-2","test-2"]}', '{"selected_ids":["test-99"]}',
            '{"selected_ids":[1]}', '{"selected_ids":[" "]}', '{"selected_ids":"test-1"}',
            '{"selected_ids":["test-0","test-1","test-2","test-3","test-4"]}',
            '{"selected_ids":[],"title":"extra"}', '{"selected_ids":[],"selected_ids":[]}',
        ):
            with self.subTest(value=value), self.assertRaises(ProviderUnavailable):
                self.reply(value)
                self.provider.rank(self.candidates, timeout_seconds=1)

    def test_non_200_never_reads_response_and_never_retries(self) -> None:
        for status in (401, 403, 429, 500):
            with self.subTest(status=status):
                self.connection.request.reset_mock()
                self.response.status = status
                with self.assertRaises(ProviderUnavailable) as raised:
                    self.provider.rank(self.candidates, timeout_seconds=1)
                self.assertEqual(raised.exception.reason, f"http_{status}")
                self.connection.request.assert_called_once()
        self.response.read.assert_not_called()

    def test_total_timeout_even_if_transport_stalls(self) -> None:
        release = Event()
        started = Event()
        finished = Event()

        def wait_for_network(*args, **kwargs) -> None:
            started.set()
            release.wait(2)
            finished.set()
            raise TimeoutError

        self.connection.request.side_effect = wait_for_network
        try:
            with self.assertRaises(ProviderUnavailable) as raised:
                self.provider.rank(self.candidates, timeout_seconds=0.05)
            self.assertEqual(raised.exception.reason, "timeout")
            self.assertTrue(started.wait(1))
            self.assertFalse(finished.is_set())
        finally:
            release.set()
        self.assertTrue(finished.wait(2))
        self.connection.request.assert_called_once()

    def test_missing_key_and_private_candidates_prevent_network(self) -> None:
        with self.assertRaises(ProviderUnavailable) as raised:
            QwenRankingProvider(None).rank(self.candidates, timeout_seconds=1)
        self.assertEqual(raised.exception.reason, "missing_key")
        with self.assertRaises(ProviderUnavailable):
            self.provider.rank([self.candidates[0], material(90, allow_provider_processing=False)], timeout_seconds=1)
        self.http.assert_not_called()

    def test_truncated_or_oversized_response_is_rejected(self) -> None:
        self.response.read.return_value = b"x" * (64 * 1024 + 1)
        with self.assertRaises(ProviderUnavailable) as raised:
            self.provider.rank(self.candidates, timeout_seconds=1)
        self.assertEqual(raised.exception.reason, "response_too_large")
        self.response.read.return_value = b'{"choices":[{"finish_reason":"length","message":{"content":"{}"}}]}'
        with self.assertRaises(ProviderUnavailable):
            self.provider.rank(self.candidates, timeout_seconds=1)


class LocalKnowledgePoolTests(unittest.TestCase):
    def test_curated_approval_source_and_date_are_required(self) -> None:
        valid = material(1).model_dump(mode="json", exclude={"allow_provider_processing"})
        rows = [valid]
        for number, change in enumerate((
            {"approved": False}, {"approved": 1}, {"source_name": ""}, {"source_url": "javascript:alert(1)"},
            {"source_url": "https://127.0.0.1/private"}, {"license": " "}, {"verified_at": "2027-01-01"},
            {"category": "news"},
        ), start=2):
            rows.append({**valid, "id": f"test-{number}", **change})
        with TemporaryDirectory() as directory:
            path = Path(directory) / "knowledge.json"
            path.write_text(json.dumps(rows), encoding="utf-8")
            selected = JsonKnowledgePool(path).read_approved(date(2026, 11, 16))
            self.assertEqual([item.id for item in selected], ["test-1"])
            self.assertFalse(selected[0].allow_provider_processing)
            path.write_text(json.dumps([valid, valid]), encoding="utf-8")
            with self.assertRaises(ProviderUnavailable) as raised:
                JsonKnowledgePool(path).read_approved(date(2026, 11, 16))
            self.assertEqual(raised.exception.reason, "duplicate_material")

    def test_default_provider_does_not_load_key_when_pool_not_configured(self) -> None:
        with patch("app.services.daily_brief_sources.os.getenv", new=Mock(return_value=None)) as config:
            self.assertIsNone(get_brief_providers().ranker)
            config.assert_called_once_with("DAILY_BRIEF_KNOWLEDGE_PATH")
