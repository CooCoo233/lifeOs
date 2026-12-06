import json
import unittest
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import AUTH_TRUSTED_ORIGINS
from tests.access_tokens import issue_access_token
from app.db.database import create_db_engine
from app.main import create_app
from app.models import DailyBrief, DailyBriefItem, User
from app.schemas.daily_brief import DailyBriefResource
from app.services.daily_brief import CollectionResult, DailyBriefService, Trigger
from app.services.daily_brief_sources import (
    BriefProviders, KnowledgeMaterial, ProviderUnavailable, RankingProvider, get_brief_providers,
)
from scripts.collect_daily_brief import main as collect_cli
from tests.run_isolated import prepare_fixture

PATH = "/api/daily-brief"
RETRY = f"{PATH}/retry"
NOW = datetime(2026, 11, 15, 22, 0, tzinfo=UTC)


def material(number: int, **overrides: object) -> KnowledgeMaterial:
    return KnowledgeMaterial.model_validate({
        "id": f"test-{number}", "category": "科学与自然", "title": f"标题 {number}",
        "summary": "摘要", "content": "原始正文", "source_name": "测试来源",
        "source_url": "https://example.org/knowledge", "verified_at": date(2026, 10, 1),
        "license": "test license", "approved": True, "allow_provider_processing": True,
        "published_at": NOW - timedelta(hours=12), **overrides,
    })


class FakeKnowledge:
    def __init__(self, *items: KnowledgeMaterial) -> None:
        self.items = items

    def read_approved(self, day: date) -> tuple[KnowledgeMaterial, ...]:
        return self.items


class FakeRanker:
    def __init__(self, result: object = None) -> None:
        self.result = result
        self.calls = 0
        self.candidates: list[str] = []

    def rank(self, candidates: Sequence[KnowledgeMaterial], *, timeout_seconds: float):
        self.calls += 1
        self.candidates = [item.id for item in candidates]
        return self.result if self.result is not None else list(reversed(self.candidates[:4]))


class BlockingRanker(FakeRanker):
    def __init__(self) -> None:
        super().__init__()
        self.started = Event()
        self.release = Event()

    def rank(self, candidates: Sequence[KnowledgeMaterial], *, timeout_seconds: float):
        self.started.set()
        if not self.release.wait(timeout_seconds):
            raise ProviderUnavailable
        return super().rank(candidates, timeout_seconds=timeout_seconds)


def providers(ranker: RankingProvider | None = None, *items: KnowledgeMaterial) -> BriefProviders:
    return BriefProviders(FakeKnowledge(*(items or (material(1), material(2)))), ranker)


class DailyBriefTests(unittest.TestCase):
    def setUp(self) -> None:
        work = TemporaryDirectory(prefix="lifeos-daily-brief-")
        self.addCleanup(work.cleanup)
        self.path = Path(work.name, "brief.sqlite").resolve()
        self.url = f"sqlite:///{self.path.as_posix()}"
        self.engine = create_db_engine(self.url)
        self.addCleanup(self.engine.dispose)
        prepare_fixture(self.engine, self.path)
        with Session(self.engine) as db, db.begin():
            users = [User(username=name, password_hash="not-used-by-bearer-test") for name in ("brief_a", "brief_b")]
            db.add_all(users)
            db.flush()
            self.a, self.b = ({"Authorization": f"Bearer {issue_access_token(db, user.id)}"} for user in users)
        self.now = NOW
        self.providers = BriefProviders()
        self.enterContext(patch.multiple("app.db.database", engine=self.engine,
                                         SessionLocal=sessionmaker(bind=self.engine)))
        self.enterContext(patch("app.routers.daily_brief.DailyBriefService", side_effect=self.service))
        self.app = create_app()
        self.app.dependency_overrides[get_brief_providers] = lambda: self.providers
        self.client = self.enterContext(TestClient(self.app))

    def service(self, providers: BriefProviders) -> DailyBriefService:
        return DailyBriefService(providers, clock=lambda: self.now)

    def collect(self, trigger: Trigger = "scheduled") -> DailyBriefResource:
        with Session(self.engine) as db:
            return self.service(self.providers).collect(db, trigger)

    def count(self, model: type[DailyBrief | DailyBriefItem]) -> int:
        with Session(self.engine) as db:
            return db.scalar(select(func.count()).select_from(model))

    def test_auth_and_origin_and_no_client_date(self) -> None:
        paths = [self.client.get(PATH), self.client.post(RETRY)]
        self.assertEqual([response.status_code for response in paths], [401, 401])
        for response in paths:
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")
        self.assertEqual(self.client.post(RETRY, headers={**self.a, "Origin": "https://other.example"}).status_code, 403)
        self.assertEqual(self.client.post(RETRY, headers=self.a, json={"date": "2026-11-15"}).status_code, 422)
        self.assertEqual(self.client.post(RETRY, headers=self.a, params={"date": "2026-11-15"}).status_code, 422)
        self.assertEqual(self.count(DailyBrief), 0)

    def test_configured_providers_publish_curated_content_through_api(self) -> None:
        path = self.path.with_name("knowledge-fixture.json")
        entries = [
            material(1, content="核准正文一"),
            material(2, content="核准正文二"),
            material(3, content="仅限本地的核准正文", allow_provider_processing=False),
        ]
        path.write_text(json.dumps([entry.model_dump(mode="json") for entry in entries]), encoding="utf-8")
        settings = {
            "DAILY_BRIEF_KNOWLEDGE_PATH": str(path),
            "DASHSCOPE_API_KEY": "fixture-only",
        }
        self.app.dependency_overrides.pop(get_brief_providers)
        with (
            patch("app.services.daily_brief_sources.os", SimpleNamespace(getenv=settings.get)),
            patch("app.services.daily_brief_sources.http.client.HTTPSConnection") as transport,
        ):
            conn = transport.return_value
            mock_response = conn.getresponse.return_value.__enter__.return_value
            mock_response.status = 200
            mock_response.read.return_value = json.dumps({
                "choices": [{"finish_reason": "stop", "message": {"content": '{"selected_ids":["test-2"]}'}}],
            }).encode()
            self.assertEqual(self.client.get(PATH, headers=self.a).json()["status"], "unavailable")
            transport.assert_not_called()
            response = self.client.post(RETRY, headers=self.a)
            self.assertEqual(response.status_code, 200)
            body = response.json()
            self.assertEqual(body["status"], "ready")
            self.assertEqual(body["items"][0]["title"], entries[1].title)
            self.assertCountEqual(
                [(item["title"], item["content"]) for item in body["items"]],
                [(entry.title, entry.content) for entry in entries],
            )
            self.assertTrue(all(item["category"] == "knowledge" and "material_id" not in item for item in body["items"]))
            self.assertEqual(self.client.get(PATH, headers=self.b).json(), body)
            transport.assert_called_once()
            conn.request.assert_called_once()
            sent = json.loads(json.loads(conn.request.call_args.args[2])["messages"][1]["content"])
            self.assertCountEqual([item["id"] for item in sent], ["test-1", "test-2"])
        with Session(self.engine) as db:
            stored = db.scalars(select(DailyBriefItem.material_id).order_by(DailyBriefItem.display_order)).all()
            self.assertEqual(stored[0], "test-2")
            self.assertCountEqual(stored, ["test-1", "test-2", "test-3"])

    def test_reads_before_and_after_0600_do_not_claim_or_use_providers(self) -> None:
        ai = FakeRanker()
        self.providers = providers(ai)
        self.now = NOW - timedelta(seconds=1)
        expected = {
            "brief_date": "2026-11-16", "timezone": "Asia/Shanghai", "status": "pending",
            "fetched_at": None, "published_at": None, "items": [], "manual_retry_available": False,
            "unavailable_reason": None,
        }
        response = self.client.get(PATH, headers=self.a)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(response.json(), {**expected, "server_time": "2026-11-15T21:59:59Z"})
        self.assertEqual(self.client.post(RETRY, headers=self.a).status_code, 200)
        self.now = NOW
        missing = self.client.get(PATH, headers=self.a).json()
        self.assertEqual(missing, {**expected, "server_time": "2026-11-15T22:00:00Z", "status": "unavailable",
                                   "manual_retry_available": True, "unavailable_reason": "not_collected"})
        self.assertEqual(self.count(DailyBrief), 0)
        self.assertEqual(ai.calls, 0)

    def test_successful_manual_is_shared_and_cannot_be_replaced(self) -> None:
        ai = FakeRanker()
        self.providers = providers(ai, *(material(i) for i in range(4)))
        headers = {**self.a, **({"Origin": next(iter(AUTH_TRUSTED_ORIGINS))} if AUTH_TRUSTED_ORIGINS else {})}
        response = self.client.post(RETRY, headers=headers, json={})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "ready")
        self.assertIsNone(data["unavailable_reason"])
        self.assertFalse(data["manual_retry_available"])
        self.assertEqual(data["published_at"], "2026-11-15T22:00:00Z")
        self.assertEqual(data["fetched_at"], data["published_at"])
        self.assertEqual([i["category"] for i in data["items"]], ["knowledge"] * 4)
        self.assertEqual([i["display_order"] for i in data["items"]], [1, 2, 3, 4])
        self.assertEqual(data["items"][0]["published_at"], "2026-11-15T10:00:00Z")
        self.assertEqual(self.client.get(PATH, headers=self.b).json(), data)
        self.assertEqual(self.client.post(RETRY, headers=self.b).json(), data)
        self.assertEqual(self.collect().model_dump(mode="json"), data)
        self.assertEqual(ai.calls, 1)
        self.assertEqual([i["title"] for i in data["items"]],
                         [f"标题 {key.removeprefix('test-')}" for key in reversed(ai.candidates)])
        self.assertEqual([i["content"] for i in data["items"]], ["原始正文"] * 4)
        self.now += timedelta(days=1)
        self.assertEqual(self.client.get(PATH, headers=self.a).json()["status"], "unavailable")
        self.assertEqual(self.count(DailyBriefItem), 4)

    def test_default_unavailable_and_manual_attempt_is_shared(self) -> None:
        result = self.client.post(RETRY, headers=self.a).json()
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(result["unavailable_reason"], "insufficient_content")
        self.assertFalse(result["manual_retry_available"])
        ai = FakeRanker()
        self.providers = providers(ai)
        self.assertEqual(self.client.post(RETRY, headers=self.b).json(), result)
        self.assertEqual(ai.calls, 0)
        self.assertEqual(self.collect().status, "ready")
        self.assertEqual(ai.calls, 1)
        self.assertEqual(self.count(DailyBriefItem), 2)

    def test_invalid_ranking_discards_entire_result_and_uses_local_order(self) -> None:
        for index, result in enumerate(("not-json", "", ["unknown"], ["test-8", "test-8"], [1])):
            with self.subTest(result=result):
                self.now += timedelta(days=8)
                entries = [material(i) for i in (8, 9, 10, 11)]
                fake = FakeRanker(result)
                self.providers = providers(fake, *entries)
                with Session(self.engine) as db:
                    expected = self.service(providers(None, *reversed(entries)))._collect(
                        db, self.now.date() + timedelta(days=1),
                    )
                with self.assertLogs("app.services.daily_brief", level="WARNING"):
                    published = self.collect()
                self.assertEqual([item.title for item in published.items], [item.title for item in expected.items])
                self.assertEqual(fake.calls, 1)

    def test_short_ranking_keeps_first_choice_and_prefers_other_topic_for_backfill(self) -> None:
        entries = [material(i) for i in range(3)] + [material(3, category="心理与认知")]
        self.providers = providers(FakeRanker(["test-1"]), *entries)
        items = self.collect().items
        self.assertEqual([item.title for item in items][:2], ["标题 1", "标题 3"])
        self.assertEqual(len(items), 4)

    def test_seven_shanghai_dates_excluded_then_material_can_reappear(self) -> None:
        ranker = FakeRanker()
        self.providers = providers(ranker, material(1))
        response = self.client.post(RETRY, headers=self.a)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get(PATH, headers=self.b).json(), response.json())
        first = DailyBriefResource.model_validate(response.json())
        self.assertEqual(len(first.items), 1)
        self.assertEqual(first.items[0].category, "knowledge")
        self.now += timedelta(days=7)
        result = self.collect()
        self.assertEqual((result.status, result.unavailable_reason), ("unavailable", "insufficient_content"))
        self.now += timedelta(days=1)
        later = self.collect()
        self.assertEqual(later.status, "ready")
        self.assertEqual(later.items[0].title, first.items[0].title)
        self.assertNotEqual(later.items[0].id, first.items[0].id)
        self.assertEqual(ranker.calls, 0)

    def test_candidate_cap_and_private_material_not_sent(self) -> None:
        ai = FakeRanker([])
        entries = [material(i) for i in range(13)] + [material(90, allow_provider_processing=False)]
        self.providers = providers(ai, *entries)
        result = self.collect()
        self.assertEqual(len(result.items), 4)
        self.assertLessEqual(len(ai.candidates), 12)
        self.assertNotIn("test-90", ai.candidates)
        self.assertEqual(ai.calls, 1)

    def test_failed_both_slots_cannot_run_a_third_attempt(self) -> None:
        ai = FakeRanker([])
        self.providers = BriefProviders(FakeKnowledge(), ai)
        self.assertTrue(self.collect().manual_retry_available)
        self.assertEqual(self.client.post(RETRY, headers=self.a).json()["status"], "unavailable")
        self.assertFalse(self.client.post(RETRY, headers=self.b).json()["manual_retry_available"])
        self.assertEqual(self.collect().status, "unavailable")
        self.assertEqual(ai.calls, 0)
        with Session(self.engine) as db:
            brief = db.scalar(select(DailyBrief))
            self.assertIsNotNone(brief.scheduled_attempted_at)
            self.assertIsNotNone(brief.manual_attempted_at)

    def test_old_attempt_cannot_publish_across_shanghai_midnight(self) -> None:
        owner = self

        class MidnightAI(FakeRanker):
            def rank(self, candidates: Sequence[KnowledgeMaterial], *, timeout_seconds: float):
                owner.now += timedelta(seconds=2)
                return super().rank(candidates, timeout_seconds=timeout_seconds)

        self.now += timedelta(hours=18, seconds=-1)
        self.providers = providers(MidnightAI())
        response = self.collect()
        self.assertEqual(response.brief_date.isoformat(), "2026-11-17")
        self.assertEqual(response.status, "pending")
        self.assertEqual(self.count(DailyBriefItem), 0)
        self.assertEqual(self.count(DailyBrief), 1)

    def test_provider_exception_is_redacted_and_does_not_cooldown_local_publish(self) -> None:
        class RateLimited(FakeRanker):
            def rank(self, candidates: Sequence[KnowledgeMaterial], *, timeout_seconds: float):
                raise ProviderUnavailable("http_429") from RuntimeError("sensitive-test-marker")

        self.providers = providers(RateLimited())
        with self.assertLogs("app.services.daily_brief", level="WARNING") as logs:
            self.assertEqual(self.collect().status, "ready")
        self.assertNotIn("sensitive-test-marker", " ".join(logs.output))
        self.assertIn("http_429", " ".join(logs.output))
        with Session(self.engine) as db:
            brief = db.scalar(select(DailyBrief))
            self.assertIsNone(brief.retry_not_before)
            self.assertIsNone(brief.manual_attempted_at)
        self.assertEqual(self.client.post(RETRY, headers=self.a).json()["status"], "ready")

    def test_concurrent_manual_and_scheduled_use_independent_connections(self) -> None:
        ai = BlockingRanker()
        self.providers = providers(ai)
        with ThreadPoolExecutor(max_workers=1) as pool:
            first = pool.submit(self.client.post, RETRY, headers=self.a)
            try:
                self.assertTrue(ai.started.wait(4))
                self.assertEqual(self.client.get(PATH, headers=self.b).json()["status"], "pending")
                duplicate = self.client.post(RETRY, headers=self.b)
                self.assertEqual(duplicate.status_code, 202)
                self.assertEqual(duplicate.json()["status"], "pending")
                other_engine = create_db_engine(self.url)
                try:
                    with Session(other_engine) as db:
                        self.assertEqual(self.service(self.providers).collect(db, "scheduled").status, "pending")
                finally:
                    other_engine.dispose()
                with Session(self.engine) as db:
                    brief = db.scalar(select(DailyBrief))
                    self.assertIsNone(brief.scheduled_attempted_at)
            finally:
                ai.release.set()
            self.assertEqual(first.result(timeout=5).json()["status"], "ready")
        self.assertEqual(ai.calls, 1)

    def test_restarted_executor_recovers_expired_pending_without_reusing_slot(self) -> None:
        ai = FakeRanker()
        self.providers = providers(ai)
        abandoned = self.service(self.providers)
        with Session(self.engine) as db:
            claim = abandoned._claim(db, "manual")
        if isinstance(claim, CollectionResult):
            self.fail(f"Expected a committed claim, got {claim.outcome}")
        self.assertEqual(self.client.get(PATH, headers=self.b).json()["status"], "pending")
        self.now += timedelta(seconds=31)
        report = self.client.get(PATH, headers=self.a).json()
        self.assertEqual(report["unavailable_reason"], "attempt_expired")
        self.assertFalse(report["manual_retry_available"])
        self.assertEqual(self.client.post(RETRY, headers=self.a).json()["status"], "unavailable")
        self.assertEqual(ai.calls, 0)
        self.assertEqual(self.collect().status, "ready")
        with Session(self.engine) as db:
            late = abandoned._finish(db, claim, abandoned._collect(db, claim.day))
        self.assertEqual(late.outcome, "attempt_superseded")
        self.assertEqual(self.count(DailyBriefItem), 2)

    def test_failure_after_content_write_rolls_back_and_expiry_allows_other_slot(self) -> None:
        self.providers = providers(FakeRanker())
        with self.engine.begin() as db:
            db.exec_driver_sql("""CREATE TRIGGER injected_publish_failure BEFORE UPDATE ON daily_briefs
                WHEN NEW.status = 'published' BEGIN SELECT RAISE(ABORT, 'sensitive-test-marker'); END""")
        with self.assertLogs("app.routers.daily_brief", level="ERROR") as logs:
            result = self.client.post(RETRY, headers=self.a)
        self.assertEqual(result.status_code, 500)
        self.assertEqual(result.json(), {"detail": "无法处理每日简报"})
        self.assertNotIn("sensitive-test-marker", " ".join(logs.output))
        self.assertEqual(self.count(DailyBriefItem), 0)
        self.assertEqual(self.client.get(PATH, headers=self.a).json()["status"], "pending")
        with self.engine.begin() as db:
            db.exec_driver_sql("DROP TRIGGER injected_publish_failure")
        self.now += timedelta(seconds=31)
        self.assertEqual(self.collect().status, "ready")

    def test_sqlite_rejects_invalid_items_and_published_mutations(self) -> None:
        self.providers = providers(FakeRanker())
        self.assertEqual(self.collect().status, "ready")
        insert_draft = ("INSERT INTO daily_briefs (id, brief_date, timezone, status, created_at, updated_at) "
                        "VALUES (?, ?, 'Asia/Shanghai', 'failed', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)")
        insert_item = ("INSERT INTO daily_brief_items "
                       "(id, brief_id, category, title, summary, content, source_name, display_order, material_id, created_at) "
                       "VALUES (?, ?, ?, 'title', 'summary', 'content', 'source', ?, ?, CURRENT_TIMESTAMP)")
        with self.engine.begin() as db:
            db.exec_driver_sql(insert_draft, ("draft", "2026-11-15"))
            db.exec_driver_sql(insert_item, ("item", "draft", "joke", 1, None))
            db.exec_driver_sql(insert_draft, ("empty", "2026-11-14"))
            db.exec_driver_sql(insert_draft, ("gap", "2026-11-13"))
            db.exec_driver_sql(insert_item, ("gap-item", "gap", "knowledge", 2, "stable-id"))
        publish = ("UPDATE daily_briefs SET status='published', fetched_at=CURRENT_TIMESTAMP, "
                   "published_at=CURRENT_TIMESTAMP WHERE id=?")
        for statement, args in (
            (insert_draft, ("dup-date", "2026-11-16")),
            (insert_item, ("orphan", "missing", "joke", 1, None)),
            (insert_item, ("bad-category", "draft", "joke", 2, "test-1")),
            (insert_item, ("dup-order", "draft", "knowledge", 1, "test-1")),
            (insert_item, ("dup-material", "gap", "knowledge", 1, "stable-id")),
            (insert_item, ("out-of-range", "gap", "knowledge", 5, "other-id")),
            (publish, ("draft",)),
            (publish, ("empty",)),
            (publish, ("gap",)),
            ("DELETE FROM daily_briefs WHERE status='published'", ()),
            ("UPDATE daily_briefs SET status='failed' WHERE status='published'", ()),
            ("UPDATE daily_brief_items SET title='changed' WHERE brief_id NOT IN ('draft', 'gap')", ()),
            ("DELETE FROM daily_brief_items WHERE brief_id NOT IN ('draft', 'gap')", ()),
            ("INSERT OR REPLACE INTO daily_briefs (id,brief_date,timezone,status,created_at,updated_at) "
             "VALUES ('replace', '2026-11-16', 'Asia/Shanghai', 'failed', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)", ()),
        ):
            with self.subTest(statement=statement), self.assertRaises(IntegrityError), self.engine.begin() as db:
                db.exec_driver_sql(statement, args)
        self.assertEqual(len(self.client.get(PATH, headers=self.a).json()["items"]), 2)

    def test_cli_applies_same_scheduled_slot_without_real_provider(self) -> None:
        with (
            patch("scripts.collect_daily_brief.DailyBriefService", side_effect=self.service),
            patch("scripts.collect_daily_brief.get_brief_providers", return_value=BriefProviders()),
        ):
            self.assertEqual(collect_cli(["--database", str(self.path), "--trigger", "scheduled"]), 2)
            self.assertEqual(collect_cli(["--database", str(self.path), "--trigger", "scheduled"]), 2)
        self.assertEqual(self.count(DailyBrief), 1)
        self.assertEqual(self.count(DailyBriefItem), 0)
        self.assertTrue(self.client.get(PATH, headers=self.a).json()["manual_retry_available"])
