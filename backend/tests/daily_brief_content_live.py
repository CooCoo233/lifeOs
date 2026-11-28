"""Explicitly selected live acceptance; never discovered by the normal test suite."""

import json
import os
import re
from time import monotonic
from unittest.mock import patch

from sqlalchemy.orm import Session

from app.services import daily_brief_sources as sources
from tests.test_daily_brief_content import DAY, ContentAcceptance


class LiveKnowledgeAcceptance(ContentAcceptance):
    def test_single_live_qwen_request_and_isolated_publish(self) -> None:
        self.prepare()
        key = os.getenv("DASHSCOPE_API_KEY")
        with Session(self.engine) as db:
            baseline = [row.id for row in self.service(sources.BriefProviders(self.pool))._collect(db, DAY).items]
        evidence = {"status": "missing_key" if not key or not key.strip() else "not_sent", "calls": 0}
        capture = {}
        send = sources._post_qwen
        case = self

        class ObservedRanker:
            def rank(self, candidates, *, timeout_seconds: float):
                capture["eligible_count"] = len(candidates)
                capture["candidate_ids"] = [item.id for item in candidates]
                start = monotonic()
                try:
                    ids = sources.QwenRankingProvider(key).rank(candidates, timeout_seconds=timeout_seconds)
                    capture["selected_ids"] = ids
                    return ids
                except sources.ProviderUnavailable as exc:
                    evidence["status"] = exc.reason
                    raise
                finally:
                    evidence["model_ms"] = round((monotonic() - start) * 1000)

        def guarded_send(body: bytes, api_key: str, timeout: float) -> bytes:
            if evidence["calls"] != 0:
                raise sources.ProviderUnavailable("unexpected_retry")
            payload = json.loads(body)
            outgoing = json.loads(payload["messages"][1]["content"])
            if not 2 <= len(outgoing) <= 12 or not all(
                set(row) == {"id", "category", "title", "content"}
                and row["id"] in case.items and case.items[row["id"]].allow_provider_processing
                and all(row[field] == getattr(case.items[row["id"]], field) for field in row)
                for row in outgoing
            ):
                evidence["status"] = "egress_refused"
                raise sources.ProviderUnavailable("egress_refused")
            evidence["calls"] += 1
            response = send(body, api_key, timeout)
            evidence["http"] = 200
            model = json.loads(response).get("model")
            if isinstance(model, str) and re.fullmatch(r"[a-zA-Z0-9._-]{1,64}", model):
                evidence["model"] = model
            return response

        self.providers = sources.BriefProviders(self.pool, ObservedRanker() if key and key.strip() else None)
        with patch.object(sources, "_post_qwen", side_effect=guarded_send):
            response, published = self.checked_publish(4)
        self.assertEqual(response["status"], "ready")
        selected = capture.get("selected_ids", [])
        if selected:
            self.assertEqual(published[:len(selected)], selected)
        else:
            self.assertEqual(published, baseline)
        topics = lambda ids: [self.items[key].category for key in ids]
        print("CONTENT_EVIDENCE " + json.dumps({
            **evidence, **capture,
            "status": "valid_selection" if "selected_ids" in capture else evidence["status"],
            "day": DAY.isoformat(), "fixture_name": self.path.name,
            "baseline": baseline, "baseline_topics": topics(baseline),
            "published": published, "published_topics": topics(published),
            "local_additions": published[len(selected):], "items": response["items"],
        }, ensure_ascii=True), flush=True)
