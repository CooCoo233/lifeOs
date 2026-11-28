"""Acceptance of the shipped corpus using the existing isolated backend runner."""

import json
import unittest
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import get_args
from unittest.mock import patch

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DailyBrief, DailyBriefItem
from app.services.daily_brief_sources import (
    BriefProviders, JsonKnowledgePool, ProviderUnavailable, QwenRankingProvider, Topic,
)
from tests import test_daily_brief as fixtures
from tests.run_isolated import verify_fixture

CORPUS = Path(__file__).resolve().parents[1] / "data" / "daily_brief" / "knowledge.zh-CN.json"
DAY = date(2026, 11, 17)
ACCEPTANCE_TIME = datetime(2026, 11, 17, 2, tzinfo=UTC)


# Reuse the existing setup without re-running all inherited tests in discovery.
class ContentAcceptance(unittest.TestCase):
    setUp = fixtures.DailyBriefTests.setUp
    service = fixtures.DailyBriefTests.service
    count = fixtures.DailyBriefTests.count

    def prepare(self) -> None:
        self.now = ACCEPTANCE_TIME
        self.pool = JsonKnowledgePool(CORPUS)
        self.items = {row.id: row for row in self.pool.read_approved(DAY)}
        self.assertEqual(len(self.items), 42)
        verify_fixture(self.engine, self.path)

    def checked_publish(self, size: int) -> tuple[dict, list[str]]:
        post = self.client.post(fixtures.RETRY, headers=self.a)
        self.assertEqual(post.status_code, 200)
        expected = post.json()
        for user in (self.a, self.b):
            self.assertEqual(self.client.get(fixtures.PATH, headers=user).json(), expected)
        self.assertEqual(self.client.post(fixtures.RETRY, headers=self.b).json(), expected)
        self.assertEqual(self.count(DailyBrief), 1)
        with Session(self.engine) as db:
            rows = db.scalars(select(DailyBriefItem).order_by(DailyBriefItem.display_order)).all()
            self.assertEqual(len(rows), size)
            keys = [row.material_id for row in rows]
            for position, (wire, row) in enumerate(zip(expected["items"], rows, strict=True), start=1):
                item = self.items[row.material_id]
                self.assertEqual(wire["id"], row.id)
                self.assertEqual((wire["category"], row.category), ("knowledge", "knowledge"))
                self.assertEqual((wire["display_order"], row.display_order), (position, position))
                self.assertNotIn("material_id", wire)
                for field in ("title", "summary", "content", "source_name", "source_url"):
                    self.assertEqual(wire[field], getattr(row, field))
                    self.assertEqual(wire[field], getattr(item, field))
        self.assertEqual(len(set(keys)), size)
        with self.engine.connect() as conn:
            self.assertEqual(conn.exec_driver_sql("PRAGMA integrity_check").scalars().all(), ["ok"])
            self.assertEqual(conn.exec_driver_sql("PRAGMA foreign_keys").scalar_one(), 1)
            self.assertEqual(conn.exec_driver_sql("PRAGMA foreign_key_check").all(), [])
        return expected, keys


class KnowledgeCorpusTests(ContentAcceptance):
    def test_corpus_schema_distribution_and_permissions(self) -> None:
        self.prepare()
        raw = json.loads(CORPUS.read_text(encoding="utf-8"))
        self.assertEqual(len(raw), len(self.items))
        self.assertEqual(Counter(x.category for x in self.items.values()), {topic: 6 for topic in get_args(Topic)})
        self.assertEqual(len({x.source_url for x in self.items.values()}), 42)
        self.assertEqual({x.verified_at for x in self.items.values()}, {DAY})
        self.assertGreaterEqual(sum(x.allow_provider_processing for x in self.items.values()), 2)
        for item in self.items.values():
            self.assertTrue(item.source_url.startswith("https://"))
            self.assertEqual("经批准的第三方排序" in item.license, item.allow_provider_processing)

    def test_mock_qwen_and_fallback_publish_the_curated_corpus(self) -> None:
        self.prepare()
        with Session(self.engine) as db:
            local_service = self.service(BriefProviders(self.pool))
            baseline = [row.id for row in local_service._collect(db, DAY).items]
            self.assertEqual(baseline, [row.id for row in local_service._collect(db, DAY).items])
            self.assertEqual(len({self.items[key].category for key in baseline}), 4)
        for index, scenario in enumerate(("valid", "short", "timeout", "401", "429", "unknown", "duplicate")):
            with self.subTest(scenario=scenario):
                self.now = ACCEPTANCE_TIME + timedelta(days=index)
                day = self.now.date()
                with Session(self.engine) as db:
                    local = [row.id for row in local_service._collect(db, day).items]
                sent: list[str] = []
                chosen: list[str] = []

                def mock_http(body: bytes, _key: str, _budget: float) -> bytes:
                    payload = json.loads(body)
                    outgoing = json.loads(payload["messages"][1]["content"])
                    sent.extend(row["id"] for row in outgoing)
                    if scenario == "timeout":
                        raise TimeoutError
                    if scenario in {"401", "429"}:
                        # Status mapping itself is tested at the mock HTTPSConnection boundary.
                        raise ProviderUnavailable(f"http_{scenario}")
                    selected = {
                        "unknown": ["not-in-pool"],
                        "duplicate": [sent[0]] * 2,
                        "short": [sent[-1]],
                        "valid": list(reversed(sent[-4:])),
                    }[scenario]
                    chosen.extend(selected)
                    return json.dumps({"choices": [{
                        "finish_reason": "stop",
                        "message": {"content": json.dumps({"selected_ids": selected})},
                    }]}).encode()

                self.providers = BriefProviders(self.pool, QwenRankingProvider("fixture-only"))
                with patch("app.services.daily_brief_sources._post_qwen", side_effect=mock_http) as transport:
                    response = self.client.post(fixtures.RETRY, headers=self.a)
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.json()["status"], "ready")
                    transport.assert_called_once()
                with Session(self.engine) as db:
                    published = db.execute(select(DailyBriefItem.material_id)
                        .join(DailyBrief).where(DailyBrief.brief_date == day)
                        .order_by(DailyBriefItem.display_order)).scalars().all()
                self.assertEqual(len(set(published)), 4)
                self.assertTrue(2 <= len(sent) <= 12)
                self.assertTrue(all(self.items[key].allow_provider_processing for key in sent))
                if scenario in {"valid", "short"}:
                    self.assertEqual(published[:len(chosen)], chosen)
                else:
                    self.assertEqual(published, local)

    def test_one_and_empty_real_corpus_subsets(self) -> None:
        self.prepare()
        entry = next(iter(self.items.values()))
        self.providers = BriefProviders(fixtures.FakeKnowledge(entry))
        response, keys = self.checked_publish(1)
        self.assertEqual(response["status"], "ready")
        self.assertEqual(keys, [entry.id])
        self.now += timedelta(days=1)
        self.providers = BriefProviders(fixtures.FakeKnowledge())
        result = self.client.post(fixtures.RETRY, headers=self.a).json()
        self.assertEqual((result["status"], result["unavailable_reason"]), ("unavailable", "insufficient_content"))
        self.assertEqual(result["items"], [])
