import logging
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory
from threading import Barrier
from time import time
from unittest.mock import patch

import jwt
from fastapi.testclient import TestClient
from sqlalchemy import event, select, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.config import ALGORITHM, AUTH_COOKIE_NAME, SECRET_KEY
from app.core.security import hash_password
from app.db.database import create_db_engine, get_db
from app.db.migrations import migrate
from app.main import create_app
from app.models import AuthRefreshUse, AuthSession, User
from app.services.auth_sessions import _refresh_stash, record_activity
from app.services.habit_rules import business_day


class CookieSessionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.password = token_urlsafe(24)
        cls.password_hash = hash_password(cls.password)

    def setUp(self):
        directory = self.enterContext(TemporaryDirectory(prefix="lifeos-sessions-"))
        self.engine = create_db_engine(f"sqlite:///{(Path(directory) / 'isolated.sqlite').as_posix()}")
        self.addCleanup(self.engine.dispose)
        migrate(self.engine)
        with Session(self.engine) as db, db.begin():
            db.add_all([User(username=name, password_hash=self.password_hash) for name in ("first", "second")])

        def test_db():
            with Session(self.engine) as db:
                yield db

        self.app = create_app()
        self.app.dependency_overrides[get_db] = test_db
        self.origin = "http://127.0.0.1:5173"
        self.headers = {"Origin": self.origin}
        self.client = TestClient(self.app, base_url=self.origin)
        self.addCleanup(self.client.close)
        self.enterContext(patch("app.routers.auth.AUTH_TRUSTED_ORIGINS", {self.origin, "https://lifeos.example.test"}))
        self.now = int(time())
        self.clock = self.enterContext(patch("app.services.auth_sessions.now_seconds", side_effect=lambda: self.now))

    def login(self, *, client=None, account="first", remember=False):
        return (client or self.client).post("/api/auth/login", headers=self.headers, json={
            "username": account, "password": self.password, "cookie_session": True, "remember_me": remember,
        })

    def cookie(self, response):
        token = response.cookies.get(AUTH_COOKIE_NAME)
        self.assertTrue(bool(token), "缺少刷新 Cookie")
        return token

    def refresh(self, client=None, expected_id=None):
        return (client or self.client).post("/api/auth/refresh", headers=self.headers, json={"session_id": expected_id})

    def post_cookie(self, endpoint, token, payload=None):
        with closing(TestClient(self.app, base_url=self.origin)) as client:
            client.cookies.set(AUTH_COOKIE_NAME, token)
            return client.post(f"/api/auth/{endpoint}", headers=self.headers, json=payload)

    def claims(self, response):
        return jwt.decode(response.json()["access_token"], SECRET_KEY, algorithms=[ALGORITHM])

    def bearer(self, response):
        return {"Authorization": "Bearer " + response.json()["access_token"]}

    def logout(self, *, authorization=None, cookie=None, expected=None, include_origin=True, origin=None):
        headers = {}
        if include_origin:
            headers["Origin"] = self.origin if origin is None else origin
        if authorization is not None:
            headers.update(authorization)
        if cookie is not None:
            headers["Cookie"] = f"{AUTH_COOKIE_NAME}={cookie}"
        with closing(TestClient(self.app, base_url=self.origin)) as client:
            return client.post("/api/auth/logout", headers=headers, json={"session_id": expected})

    def revoked_at(self, grant):
        with Session(self.engine) as db:
            return db.get(AuthSession, self.claims(grant)["sid"]).revoked_at

    def expect_revoked(self, response, grant):
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.headers["x-lifeos-logout"], "revoked")
        self.assertEqual(response.content, b"")
        self.assertEqual(self.revoked_at(grant), self.now)

    def independent_login(self, account="first"):
        with closing(TestClient(self.app, base_url=self.origin)) as client:
            return self.login(client=client, account=account)

    def test_cookie_modes_and_rotation_store_only_digests(self):
        for remember in (False, True):
            with self.subTest(remember=remember):
                login = self.login(remember=remember)
                self.assertEqual(login.status_code, 200)
                self.assertEqual(set(login.json()), {"access_token", "token_type", "user"})
                self.assertEqual(login.headers["cache-control"], "no-store")
                attributes = set(login.headers["set-cookie"].split("; ")[1:])
                expected = {"HttpOnly", "Path=/api/auth", "SameSite=lax"}
                if remember:
                    expected.add("Max-Age=2592000")
                self.assertEqual(attributes, expected)
                old = self.cookie(login)
                self.now += 60
                rotated = self.refresh(expected_id=self.claims(login)["sid"])
                self.assertEqual(rotated.status_code, 200)
                replacement = self.cookie(rotated)
                self.assertTrue(old != replacement)
                self.assertEqual(self.claims(rotated)["sid"], self.claims(login)["sid"])
                self.assertTrue(login.json()["access_token"] != rotated.json()["access_token"])
                with Session(self.engine) as db:
                    session = db.get(AuthSession, self.claims(login)["sid"])
                    previous = db.scalar(select(AuthRefreshUse).where(AuthRefreshUse.session_id == session.id))
                    self.assertTrue(session.refresh_digest == sha256(replacement.encode()).hexdigest())
                    self.assertTrue(previous.digest == sha256(old.encode()).hexdigest())
                    self.assertTrue(previous.replaced_by_digest == session.refresh_digest)
                    self.assertEqual(session.last_activity_at, session.created_at)
                if remember:
                    self.assertIn("Max-Age=2591940", rotated.headers["set-cookie"])

    def test_production_cookie_and_deletion_attributes(self):
        with (
            closing(TestClient(self.app, base_url="https://lifeos.example.test")) as client,
            patch("app.routers.auth.AUTH_COOKIE_NAME", "__Host-lifeos_refresh"),
            patch("app.routers.auth._COOKIE_ATTRIBUTES", {"path": "/", "httponly": True, "secure": True, "samesite": "lax"}),
        ):
            self.headers = {"Origin": "https://lifeos.example.test"}
            issued = self.login(client=client)
            self.assertEqual(issued.status_code, 200)
            self.assertEqual(set(issued.headers["set-cookie"].split("; ")[1:]), {"HttpOnly", "Secure", "Path=/", "SameSite=lax"})
            self.assertEqual(self.refresh(client=client).status_code, 200)
            cleared = client.post("/api/auth/logout", headers=self.headers)
            self.assertEqual(cleared.status_code, 204)
            self.assertTrue({"HttpOnly", "Secure", "Path=/", "SameSite=lax", "Max-Age=0"}
                            <= set(cleared.headers["set-cookie"].split("; ")[1:]))
            self.assertEqual(self.refresh(client=client).status_code, 401)

    def test_origin_is_required_before_cookie_side_effects(self):
        login = self.login()
        for headers in ({}, {"Origin": "null"}, {"Origin": self.origin + ".example"}):
            for endpoint in ("login", "refresh", "logout"):
                with self.subTest(headers=headers, endpoint=endpoint):
                    response = self.client.post(f"/api/auth/{endpoint}", headers=headers, json={
                        "username": "first", "password": self.password, "cookie_session": True,
                    } if endpoint == "login" else None)
                    self.assertEqual(response.status_code, 403)
                    self.assertEqual(response.headers["cache-control"], "no-store")
                    self.assertNotIn("set-cookie", response.headers)
        self.assertEqual(self.refresh(expected_id=self.claims(login)["sid"]).status_code, 200)

    def test_logout_without_origin_or_cookie_revokes_recognizable_sid_bearer(self):
        cli = self.client.post("/api/auth/login", json={"username": "first", "password": self.password})
        self.assertEqual(cli.status_code, 200)
        self.assertNotIn("set-cookie", cli.headers)
        self.assertRegex(self.claims(cli)["sid"], r"^[0-9a-f]{32}$")
        self.expect_revoked(self.logout(authorization=self.bearer(cli), include_origin=False), cli)
        self.assertEqual(self.client.get("/api/auth/me", headers=self.bearer(cli)).status_code, 401)
        revoked = self.now
        self.now += 1
        again = self.logout(authorization=self.bearer(cli), include_origin=False)
        self.assertEqual(again.status_code, 204)
        self.assertEqual(again.headers["x-lifeos-logout"], "already-revoked")
        self.assertEqual(again.content, b"")
        self.assertEqual(self.revoked_at(cli), revoked)

    def test_logout_with_refresh_cookie_and_no_origin_has_no_side_effects(self):
        grant = self.login()
        token = self.cookie(grant)
        cases = (
            ("no-bearer", None, token),
            ("valid-bearer", self.bearer(grant), token),
            ("invalid-bearer", {"Authorization": "Bearer invalid"}, token),
            ("empty-refresh-cookie", self.bearer(grant), ""),
        )
        for name, authorization, cookie in cases:
            with self.subTest(name=name):
                response = self.logout(authorization=authorization, cookie=cookie, include_origin=False)
                self.assertEqual(response.status_code, 403)
                self.assertEqual(response.json()["detail"], "请求来源不受信任")
                self.assertEqual(response.headers["cache-control"], "no-store")
                self.assertNotIn("set-cookie", response.headers)
                self.assertNotIn("x-lifeos-logout", response.headers)
                self.assertIsNone(self.revoked_at(grant))
        for origin in ("null", self.origin + ".example"):
            with self.subTest(origin=origin):
                response = self.logout(authorization=self.bearer(grant), cookie=token, origin=origin)
                self.assertEqual(response.status_code, 403)
                self.assertNotIn("set-cookie", response.headers)
                self.assertNotIn("x-lifeos-logout", response.headers)
                self.assertIsNone(self.revoked_at(grant))
        self.assertEqual(self.client.get("/api/auth/me", headers=self.bearer(grant)).status_code, 200)
        self.assertEqual(self.refresh(expected_id=self.claims(grant)["sid"]).status_code, 200)

    def test_logout_without_cookie_does_not_skip_origin_for_unverifiable_bearer(self):
        cli = self.client.post("/api/auth/login", json={"username": "first", "password": self.password})
        self.assertEqual(cli.status_code, 200)
        claims = self.claims(cli)
        expiry = int(datetime.now(UTC).timestamp()) + 300
        no_sid = jwt.encode({"sub": claims["sub"], "exp": expiry}, SECRET_KEY, algorithm=ALGORITHM)
        self.assertNotIn("sid", jwt.decode(no_sid, SECRET_KEY, algorithms=[ALGORITHM]))
        unknown = jwt.encode(
            {"sub": claims["sub"], "sid": "ab" * 16, "exp": expiry}, SECRET_KEY, algorithm=ALGORITHM,
        )
        expired = jwt.encode(
            {"sub": claims["sub"], "sid": claims["sid"], "exp": int(datetime.now(UTC).timestamp()) - 5},
            SECRET_KEY, algorithm=ALGORITHM,
        )
        other = self.login(account="second")
        wrong_user = jwt.encode(
            {"sub": self.claims(other)["sub"], "sid": claims["sid"], "exp": expiry},
            SECRET_KEY, algorithm=ALGORITHM,
        )
        cases = {
            "invalid": {"Authorization": "Bearer invalid"},
            "no-sid": {"Authorization": f"Bearer {no_sid}"},
            "unknown-sid": {"Authorization": f"Bearer {unknown}"},
            "expired": {"Authorization": f"Bearer {expired}"},
            "sid-for-other-user": {"Authorization": f"Bearer {wrong_user}"},
            "absent": None,
        }
        for name, authorization in cases.items():
            with self.subTest(name=name):
                response = self.logout(authorization=authorization, include_origin=False)
                self.assertEqual(response.status_code, 403)
                self.assertEqual(response.json()["detail"], "请求来源不受信任")
                self.assertEqual(response.headers["cache-control"], "no-store")
                self.assertNotIn("set-cookie", response.headers)
                self.assertNotIn("x-lifeos-logout", response.headers)
                self.assertIsNone(self.revoked_at(cli))
                self.assertIsNone(self.revoked_at(other))

    def test_logout_without_cookie_still_rejects_null_or_untrusted_origin(self):
        cli = self.client.post("/api/auth/login", json={"username": "first", "password": self.password})
        self.assertEqual(cli.status_code, 200)
        for origin in ("null", self.origin + ".example"):
            with self.subTest(origin=origin):
                response = self.logout(authorization=self.bearer(cli), origin=origin)
                self.assertEqual(response.status_code, 403)
                self.assertEqual(response.json()["detail"], "请求来源不受信任")
                self.assertNotIn("set-cookie", response.headers)
                self.assertNotIn("x-lifeos-logout", response.headers)
                self.assertIsNone(self.revoked_at(cli))
        self.assertEqual(self.client.get("/api/auth/me", headers=self.bearer(cli)).status_code, 200)

    def test_logout_without_origin_recognizes_an_expired_session(self):
        cli = self.client.post("/api/auth/login", json={"username": "first", "password": self.password})
        self.assertEqual(cli.status_code, 200)
        self.assertNotIn("set-cookie", cli.headers)
        with Session(self.engine) as db, db.begin():
            db.get(AuthSession, self.claims(cli)["sid"]).expires_at = self.now - 1
        self.expect_revoked(self.logout(authorization=self.bearer(cli), include_origin=False), cli)

    def test_refresh_replay_revokes_only_its_family_and_bearers(self):
        login = self.login()
        old = self.cookie(login)
        with closing(TestClient(self.app, base_url=self.origin)) as other:
            second = self.login(client=other, account="second")
            rotated = self.refresh()
            recovered = self.post_cookie("refresh", old)
            self.assertEqual(recovered.status_code, 200)
            self.assertEqual(self.cookie(recovered), self.cookie(rotated))
            self.assertEqual(self.claims(recovered)["sid"], self.claims(rotated)["sid"])
            self.now += 5
            replay = self.post_cookie("refresh", old)
            self.assertEqual(replay.status_code, 401)
            self.assertNotIn("set-cookie", replay.headers)
            self.assertEqual(self.refresh().status_code, 401)
            self.assertEqual(self.client.get("/api/auth/me", headers=self.bearer(rotated)).status_code, 401)
            self.assertEqual(other.get("/api/auth/me", headers=self.bearer(second)).json()["username"], "second")
            self.assertEqual(self.refresh(client=other).status_code, 200)

    def test_concurrent_refresh_replays_the_same_current_cookie(self):
        old = self.cookie(self.login())
        barrier = Barrier(2)

        def rotate(_):
            barrier.wait(timeout=5)
            return self.post_cookie("refresh", old)

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(rotate, range(2)))
        self.assertEqual(sorted(response.status_code for response in responses), [200, 200])
        cookies = [self.cookie(response) for response in responses]
        self.assertEqual(cookies[0], cookies[1])
        self.assertNotEqual(cookies[0], old)
        self.assertEqual(self.claims(responses[0])["sid"], self.claims(responses[1])["sid"])
        self.assertNotEqual(responses[0].json()["access_token"], responses[1].json()["access_token"])
        with Session(self.engine) as db:
            session = db.get(AuthSession, self.claims(responses[0])["sid"])
            uses = db.scalars(select(AuthRefreshUse).where(AuthRefreshUse.session_id == session.id)).all()
            self.assertEqual(len(uses), 1)
            self.assertIsNone(session.revoked_at)
            self.assertEqual(session.refresh_digest, sha256(cookies[0].encode()).hexdigest())
        self.assertEqual(self.post_cookie("refresh", cookies[0]).status_code, 200)

    def test_grace_replay_resends_current_cookie_without_another_rotation(self):
        login = self.login(remember=True)
        old = self.cookie(login)
        sid = self.claims(login)["sid"]
        rotated = self.refresh(expected_id=sid)
        current = self.cookie(rotated)
        digest = sha256(old.encode()).hexdigest()
        self.assertEqual(_refresh_stash.current_token(digest, sid, self.now), current)
        self.assertNotIn(current.encode(), Path(self.engine.url.database).read_bytes())
        self.assertNotIn(old.encode(), Path(self.engine.url.database).read_bytes())

        class Capture(logging.Handler):
            def __init__(self):
                super().__init__(logging.DEBUG)
                self.messages = []

            def emit(self, record):
                self.messages.append(self.format(record))

        capture = Capture()
        watched = [logging.getLogger(name) for name in ("app", "sqlalchemy", "sqlalchemy.engine")]
        previous_levels = [logger.level for logger in watched]
        for logger in watched:
            logger.setLevel(logging.DEBUG)
            logger.addHandler(capture)
        try:
            replay = self.post_cookie("refresh", old, {"session_id": sid})
        finally:
            for logger, level in zip(watched, previous_levels):
                logger.removeHandler(capture)
                logger.setLevel(level)
        self.assertEqual(replay.status_code, 200)
        self.assertEqual(set(replay.json()), {"access_token", "token_type", "user"})
        self.assertEqual(self.cookie(replay), current)
        self.assertEqual(self.claims(replay)["sid"], sid)
        self.assertNotEqual(replay.json()["access_token"], rotated.json()["access_token"])
        self.assertIn("Max-Age=", replay.headers["set-cookie"])
        self.assertEqual(replay.headers["cache-control"], "no-store")
        logged = "\n".join(capture.messages)
        self.assertNotIn(old, logged)
        self.assertNotIn(current, logged)
        self.now += 4
        repeated = self.post_cookie("refresh", old, {"session_id": sid})
        self.assertEqual(repeated.status_code, 200)
        self.assertEqual(self.cookie(repeated), current)
        with Session(self.engine) as db:
            session = db.get(AuthSession, sid)
            uses = db.scalars(select(AuthRefreshUse).where(AuthRefreshUse.session_id == sid)).all()
            self.assertEqual(len(uses), 1)
            self.assertEqual(session.refresh_digest, sha256(current.encode()).hexdigest())
            self.assertIsNone(session.revoked_at)
        self.now += 1
        late = self.post_cookie("refresh", old, {"session_id": sid})
        self.assertEqual(late.status_code, 401)
        self.assertNotIn("set-cookie", late.headers)
        self.assertIsNone(_refresh_stash.current_token(digest, sid, self.now))
        self.assertEqual(self.post_cookie("refresh", current).status_code, 401)
        self.assertNotIn(current.encode(), Path(self.engine.url.database).read_bytes())

    def test_non_predecessor_replay_conflicts_without_cookie_or_revocation(self):
        login = self.login()
        first = self.cookie(login)
        sid = self.claims(login)["sid"]
        self.now += 1
        second = self.cookie(self.refresh())
        self.now += 1
        third_response = self.refresh()
        third = self.cookie(third_response)
        replay = self.post_cookie("refresh", first)
        self.assertEqual(replay.status_code, 409)
        self.assertNotIn("set-cookie", replay.headers)
        self.assertEqual(replay.json(), {"detail": "登录会话已变更，请重试"})
        self.assertNotIn(second, replay.text)
        self.assertNotIn(third, replay.text)
        with Session(self.engine) as db:
            session = db.get(AuthSession, sid)
            self.assertIsNone(session.revoked_at)
            self.assertEqual(session.refresh_digest, sha256(third.encode()).hexdigest())
            self.assertEqual(len(db.scalars(select(AuthRefreshUse).where(AuthRefreshUse.session_id == sid)).all()), 2)
        recovered = self.post_cookie("refresh", second, {"session_id": sid})
        self.assertEqual(recovered.status_code, 200)
        self.assertEqual(self.cookie(recovered), third)
        self.assertEqual(self.claims(recovered)["sid"], sid)
        self.assertNotEqual(recovered.json()["access_token"], third_response.json()["access_token"])
        with Session(self.engine) as db:
            session = db.get(AuthSession, sid)
            self.assertEqual(session.refresh_digest, sha256(third.encode()).hexdigest())
            self.assertEqual(len(db.scalars(select(AuthRefreshUse).where(AuthRefreshUse.session_id == sid)).all()), 2)

    def test_older_digest_conflicts_while_a_later_grace_window_is_open(self):
        login = self.login()
        first = self.cookie(login)
        sid = self.claims(login)["sid"]
        self.refresh()
        self.now += 6
        current = self.cookie(self.refresh())
        replay = self.post_cookie("refresh", first)
        self.assertEqual(replay.status_code, 409)
        self.assertNotIn("set-cookie", replay.headers)
        with Session(self.engine) as db:
            self.assertIsNone(db.get(AuthSession, sid).revoked_at)
            self.assertEqual(db.get(AuthSession, sid).refresh_digest, sha256(current.encode()).hexdigest())
        self.now += 6
        late = self.post_cookie("refresh", first)
        self.assertEqual(late.status_code, 401)
        self.assertNotIn("set-cookie", late.headers)
        with Session(self.engine) as db:
            self.assertEqual(db.get(AuthSession, sid).revoked_at, self.now)
        self.assertEqual(self.post_cookie("refresh", current).status_code, 401)

    def test_refresh_session_mismatch_does_not_revoke_or_set_cookie(self):
        older = self.independent_login()
        older_cookie = self.cookie(older)
        older_sid = self.claims(older)["sid"]
        self.now += 1
        rotated = self.post_cookie("refresh", older_cookie)
        self.assertEqual(rotated.status_code, 200)
        current = self.cookie(rotated)
        newer = self.independent_login(account="second")
        newer_sid = self.claims(newer)["sid"]
        for presented in (older_cookie, current):
            mismatch = self.post_cookie("refresh", presented, {"session_id": newer_sid})
            self.assertEqual(mismatch.status_code, 409)
            self.assertNotIn("set-cookie", mismatch.headers)
        with Session(self.engine) as db:
            self.assertIsNone(db.get(AuthSession, older_sid).revoked_at)
            self.assertIsNone(db.get(AuthSession, newer_sid).revoked_at)
            self.assertEqual(db.get(AuthSession, older_sid).refresh_digest, sha256(current.encode()).hexdigest())
        self.assertEqual(self.post_cookie("refresh", self.cookie(newer)).status_code, 200)
        self.assertEqual(self.post_cookie("refresh", current, {"session_id": older_sid}).status_code, 200)

    def test_session_mismatch_outside_grace_does_not_revoke_either_session(self):
        older = self.independent_login()
        previous = self.cookie(older)
        older_sid = self.claims(older)["sid"]
        self.post_cookie("refresh", previous)
        newer = self.independent_login(account="second")
        newer_sid = self.claims(newer)["sid"]
        self.now += 5
        mismatch = self.post_cookie("refresh", previous, {"session_id": newer_sid})
        self.assertEqual(mismatch.status_code, 409)
        self.assertNotIn("set-cookie", mismatch.headers)
        with Session(self.engine) as db:
            self.assertIsNone(db.get(AuthSession, older_sid).revoked_at)
            self.assertIsNone(db.get(AuthSession, newer_sid).revoked_at)
        replay = self.post_cookie("refresh", previous)
        self.assertEqual(replay.status_code, 401)
        self.assertNotIn("set-cookie", replay.headers)
        with Session(self.engine) as db:
            self.assertEqual(db.get(AuthSession, older_sid).revoked_at, self.now)
            self.assertIsNone(db.get(AuthSession, newer_sid).revoked_at)
        self.assertEqual(self.post_cookie("refresh", self.cookie(newer)).status_code, 200)

    def test_missing_stash_inside_grace_conflicts_without_rotation(self):
        login = self.login()
        old = self.cookie(login)
        sid = self.claims(login)["sid"]
        current = self.cookie(self.refresh())
        _refresh_stash.clear()
        replay = self.post_cookie("refresh", old, {"session_id": sid})
        self.assertEqual(replay.status_code, 409)
        self.assertNotIn("set-cookie", replay.headers)
        with Session(self.engine) as db:
            session = db.get(AuthSession, sid)
            self.assertIsNone(session.revoked_at)
            self.assertEqual(session.refresh_digest, sha256(current.encode()).hexdigest())
            self.assertEqual(len(db.scalars(select(AuthRefreshUse).where(AuthRefreshUse.session_id == sid)).all()), 1)
        self.assertEqual(self.post_cookie("refresh", current).status_code, 200)

    def test_unknown_expired_and_revoked_digests_stay_unauthorized(self):
        login = self.login()
        old = self.cookie(login)
        sid = self.claims(login)["sid"]
        unknown = self.post_cookie("refresh", token_urlsafe(32), {"session_id": sid})
        self.assertEqual(unknown.status_code, 401)
        self.assertNotIn("set-cookie", unknown.headers)
        self.assertIsNone(self.revoked_at(login))
        current = self.cookie(self.refresh())
        with Session(self.engine) as db, db.begin():
            db.execute(update(AuthSession).where(AuthSession.id == sid).values(expires_at=self.now - 1))
        expired = self.post_cookie("refresh", old)
        self.assertEqual(expired.status_code, 401)
        self.assertNotIn("set-cookie", expired.headers)
        with Session(self.engine) as db:
            self.assertIsNone(db.get(AuthSession, sid).revoked_at)
        with Session(self.engine) as db, db.begin():
            db.execute(update(AuthSession).where(AuthSession.id == sid).values(expires_at=self.now + 3600))
        self.expect_revoked(self.logout(cookie=current), login)
        revoked = self.post_cookie("refresh", old)
        self.assertEqual(revoked.status_code, 401)
        self.assertNotIn("set-cookie", revoked.headers)

    def test_cli_login_is_revocable_and_tokens_without_a_live_session_are_rejected(self):
        with Session(self.engine) as db:
            user_id = db.scalar(select(User.id).where(User.username == "first"))
        cookie_grant = self.login()
        cookie_sid = self.claims(cookie_grant)["sid"]
        self.assertRegex(cookie_sid, r"^[0-9a-f]{32}$")
        self.assertEqual(self.client.get("/api/auth/me", headers=self.bearer(cookie_grant)).status_code, 200)

        cli = self.client.post("/api/auth/login", json={"username": "first", "password": self.password})
        self.assertEqual(cli.status_code, 200)
        self.assertNotIn("set-cookie", cli.headers)
        claims = self.claims(cli)
        self.assertRegex(claims["sid"], r"^[0-9a-f]{32}$")
        self.assertNotEqual(claims["sid"], cookie_sid)
        with Session(self.engine) as db:
            session = db.get(AuthSession, claims["sid"])
            self.assertIsNotNone(session)
            self.assertEqual(session.user_id, user_id)
            self.assertIsNone(session.revoked_at)
            expires_at = session.expires_at
        self.assertEqual(self.client.get("/api/auth/me", headers=self.bearer(cli)).status_code, 200)
        self.assertEqual(self.client.get("/api/auth/me", headers=self.bearer(cookie_grant)).status_code, 200)

        no_sid = jwt.encode(
            {"sub": str(user_id), "exp": int(datetime.now(UTC).timestamp()) + 300},
            SECRET_KEY, algorithm=ALGORITHM,
        )
        self.assertNotIn("sid", jwt.decode(no_sid, SECRET_KEY, algorithms=[ALGORITHM]))
        self.assertEqual(self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {no_sid}"}).status_code, 401)
        malformed = jwt.encode(
            {"sub": str(user_id), "sid": "not-a-session", "exp": int(datetime.now(UTC).timestamp()) + 300},
            SECRET_KEY, algorithm=ALGORITHM,
        )
        missing = jwt.encode(
            {"sub": str(user_id), "sid": "ab" * 16, "exp": int(datetime.now(UTC).timestamp()) + 300},
            SECRET_KEY, algorithm=ALGORITHM,
        )
        self.assertEqual(self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {malformed}"}).status_code, 401)
        self.assertEqual(self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {missing}"}).status_code, 401)
        with Session(self.engine) as db, db.begin():
            db.get(AuthSession, claims["sid"]).expires_at = self.now - 1
        self.assertEqual(self.client.get("/api/auth/me", headers=self.bearer(cli)).status_code, 401)
        with Session(self.engine) as db, db.begin():
            db.get(AuthSession, claims["sid"]).expires_at = expires_at

        self.expect_revoked(self.logout(authorization=self.bearer(cli)), cli)
        self.assertEqual(self.client.get("/api/auth/me", headers=self.bearer(cli)).status_code, 401)
        self.assertEqual(self.client.get("/api/auth/me", headers=self.bearer(cookie_grant)).status_code, 200)
        expired = jwt.encode(
            {"sub": str(user_id), "sid": claims["sid"], "exp": int(datetime.now(UTC).timestamp()) - 5},
            SECRET_KEY, algorithm=ALGORITHM,
        )
        self.assertEqual(self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code, 401)

    def test_logout_switch_and_legacy_bearer(self):
        first = self.login()
        first_token = self.cookie(first)
        second = self.login(account="second")
        self.assertEqual(self.client.get("/api/auth/me", headers=self.bearer(first)).status_code, 401)
        self.assertEqual(self.post_cookie("refresh", first_token).status_code, 401)
        conflict = self.client.post("/api/auth/logout", headers=self.headers, json={"session_id": self.claims(first)["sid"]})
        self.assertEqual(conflict.status_code, 409)
        self.assertNotIn("set-cookie", conflict.headers)
        self.assertEqual(self.refresh(expected_id=self.claims(first)["sid"]).status_code, 409)
        legacy = self.client.post("/api/auth/login", json={"username": "second", "password": self.password})
        self.assertNotIn("set-cookie", legacy.headers)
        second_cookie = self.cookie(second)
        logout = self.client.post("/api/auth/logout", headers=self.headers, json={"session_id": self.claims(second)["sid"]})
        self.expect_revoked(logout, second)
        self.assertEqual(self.post_cookie("refresh", second_cookie).status_code, 401)
        self.assertEqual(self.client.get("/api/auth/me", headers=self.bearer(second)).status_code, 401)
        self.assertEqual(self.client.get("/api/auth/me", headers=self.bearer(legacy)).status_code, 200)

    def test_logout_with_bearer_and_cookie(self):
        grant = self.login()
        response = self.logout(authorization=self.bearer(grant), cookie=self.cookie(grant))
        self.expect_revoked(response, grant)
        self.assertIn("Max-Age=0", response.headers["set-cookie"])
        self.assertEqual(response.headers["cache-control"], "no-store")

    def test_logout_with_bearer_when_cookie_missing(self):
        grant = self.login()
        self.expect_revoked(self.logout(authorization=self.bearer(grant)), grant)

    def test_logout_with_bearer_when_cookie_unknown(self):
        grant = self.login()
        self.expect_revoked(self.logout(authorization=self.bearer(grant), cookie=token_urlsafe(32)), grant)

    def test_logout_with_bearer_when_cookie_belongs_to_revoked_session(self):
        previous = self.independent_login()
        self.expect_revoked(self.logout(cookie=self.cookie(previous)), previous)
        old_revocation = self.revoked_at(previous)
        self.now += 1
        grant = self.login()
        response = self.logout(authorization=self.bearer(grant), cookie=self.cookie(previous))
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.headers["x-lifeos-logout"], "revoked")
        self.assertNotIn("set-cookie", response.headers)
        self.assertEqual(self.revoked_at(grant), self.now)
        self.assertEqual(self.revoked_at(previous), old_revocation)

    def test_logout_conflicting_cookie_preserves_another_active_session(self):
        grant = self.login()
        other = self.independent_login()
        response = self.logout(authorization=self.bearer(grant), cookie=self.cookie(other),
                               expected=self.claims(grant)["sid"])
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.headers["x-lifeos-logout"], "revoked")
        self.assertNotIn("set-cookie", response.headers)
        self.assertEqual(self.revoked_at(grant), self.now)
        self.assertIsNone(self.revoked_at(other))
        self.assertEqual(self.post_cookie("refresh", self.cookie(other)).status_code, 200)

    def test_logout_falls_back_to_valid_cookie_when_bearer_invalid(self):
        grant = self.login()
        self.expect_revoked(self.logout(authorization={"Authorization": "Bearer invalid"},
                                       cookie=self.cookie(grant)), grant)

    def test_logout_rejects_two_invalid_credentials(self):
        grant = self.login()
        response = self.logout(authorization={"Authorization": "Bearer invalid"}, cookie=token_urlsafe(32))
        self.assertEqual(response.status_code, 401)
        self.assertNotIn("set-cookie", response.headers)
        self.assertNotIn("x-lifeos-logout", response.headers)
        self.assertIsNone(self.revoked_at(grant))

    def test_logout_rejects_missing_credentials_even_with_session_hint(self):
        grant = self.login()
        response = self.logout(expected=self.claims(grant)["sid"])
        self.assertEqual(response.status_code, 401)
        self.assertNotIn("x-lifeos-logout", response.headers)
        self.assertIsNone(self.revoked_at(grant))

    def test_logout_is_idempotent_with_verified_revoked_session(self):
        grant = self.login()
        self.expect_revoked(self.logout(cookie=self.cookie(grant)), grant)
        revoked = self.now
        self.now += 1
        response = self.logout(authorization=self.bearer(grant))
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.headers["x-lifeos-logout"], "already-revoked")
        self.assertEqual(self.revoked_at(grant), revoked)

    def test_logout_rejects_the_previous_access_on_protected_api(self):
        grant = self.login()
        self.expect_revoked(self.logout(authorization=self.bearer(grant)), grant)
        response = self.client.get("/api/tasks", headers=self.bearer(grant))
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers["www-authenticate"], "Bearer")

    def test_logout_rejects_refresh_of_revoked_session(self):
        grant = self.login()
        cookie = self.cookie(grant)
        self.expect_revoked(self.logout(authorization=self.bearer(grant), cookie=cookie), grant)
        self.assertEqual(self.post_cookie("refresh", cookie).status_code, 401)

    def test_logout_hint_cannot_override_verified_session(self):
        grant = self.login()
        other = self.independent_login()
        for authorization in (None, self.bearer(grant)):
            response = self.logout(authorization=authorization, cookie=self.cookie(grant),
                                   expected=self.claims(other)["sid"])
            self.assertEqual(response.status_code, 409)
            self.assertNotIn("x-lifeos-logout", response.headers)
            self.assertNotIn("set-cookie", response.headers)
        self.assertIsNone(self.revoked_at(grant))
        self.assertIsNone(self.revoked_at(other))

    def test_logout_preserves_other_user_session_and_cookie(self):
        first = self.login()
        second = self.independent_login(account="second")
        response = self.logout(authorization=self.bearer(first), cookie=self.cookie(second),
                               expected=self.claims(first)["sid"])
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.headers["x-lifeos-logout"], "revoked")
        self.assertNotIn("set-cookie", response.headers)
        self.assertEqual(self.revoked_at(first), self.now)
        self.assertIsNone(self.revoked_at(second))
        self.assertEqual(self.client.get("/api/auth/me", headers=self.bearer(second)).status_code, 200)

    def test_logout_database_failure_rolls_back_without_success_or_cookie_deletion(self):
        grant = self.login()

        def fail_after_update(_connection, _cursor, statement, _params, _context, _many):
            if statement.startswith("UPDATE auth_sessions"):
                raise OperationalError(None, None, RuntimeError("test rollback"))

        event.listen(self.engine, "after_cursor_execute", fail_after_update)
        try:
            with self.assertLogs("app.routers.auth", level="WARNING"):
                response = self.logout(authorization=self.bearer(grant), cookie=self.cookie(grant))
        finally:
            event.remove(self.engine, "after_cursor_execute", fail_after_update)
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("set-cookie", response.headers)
        self.assertNotIn("x-lifeos-logout", response.headers)
        self.assertIsNone(self.revoked_at(grant))
        self.assertEqual(self.client.get("/api/auth/me", headers=self.bearer(grant)).status_code, 200)

    def test_idle_and_absolute_expiry_for_both_modes(self):
        for remember, idle, absolute in ((False, 7200, 43200), (True, 604800, 2592000)):
            for limit in (idle, absolute):
                with self.subTest(remember=remember, limit=limit):
                    login = self.login(remember=remember)
                    session_id = self.claims(login)["sid"]
                    self.now += limit
                    if limit == absolute:
                        with Session(self.engine) as db, db.begin():
                            db.execute(update(AuthSession).where(AuthSession.id == session_id).values(last_activity_at=self.now - 1))
                    self.assertEqual(self.refresh().status_code, 401)
                    self.assertEqual(self.client.get("/api/auth/me", headers=self.bearer(login)).status_code, 401)

    def test_only_successful_marked_business_requests_record_activity(self):
        login = self.login()
        sid = self.claims(login)["sid"]
        created = self.now
        self.now += 61
        headers = {**self.bearer(login), "X-LifeOS-Activity": "1"}
        self.assertEqual(self.client.get("/api/auth/me", headers=headers).status_code, 200)
        self.assertEqual(self.client.get("/api/tasks", headers=self.bearer(login)).status_code, 200)
        self.assertEqual(self.client.post("/api/tasks", headers=headers, json={}).status_code, 422)
        with Session(self.engine) as db:
            self.assertEqual(db.get(AuthSession, sid).last_activity_at, created)
        self.assertEqual(self.client.get("/api/tasks", headers=headers).status_code, 200)
        with Session(self.engine) as db:
            self.assertEqual(db.get(AuthSession, sid).last_activity_at, self.now)

    def _activity_fixture(self):
        def short_busy_timeout(connection, *_):
            connection.execute("PRAGMA busy_timeout = 150").close()

        event.listen(self.engine,"checkout",short_busy_timeout)
        self.addCleanup(event.remove,self.engine,"checkout",short_busy_timeout)
        with self.engine.connect() as connection:
            self.assertEqual(connection.exec_driver_sql("PRAGMA journal_mode").scalar_one(),"delete")
        grant = self.login()
        self.assertEqual(grant.status_code,200)
        sid = self.claims(grant)["sid"]
        return sid, {**self.bearer(grant),"X-LifeOS-Activity":"1"}

    def _last_activity(self,sid):
        with Session(self.engine) as db:
            return db.get(AuthSession,sid).last_activity_at

    def test_activity_writer_runs_after_request_session_releases_read_transaction(self):
        sid, headers = self._activity_fixture()
        closed = []

        def tracked_session():
            with Session(self.engine) as db:
                yield db
            closed.append(True)

        self.app.dependency_overrides[get_db] = tracked_session
        before_activity = []

        def update_after_read(*args):
            before_activity.append(bool(closed))
            return record_activity(*args)

        for path in (f"/api/v2/daily-summary?date={business_day()}","/api/tasks"):
            with self.subTest(path=path):
                self.now += 75
                closed.clear()
                before_activity.clear()
                with patch("app.main.record_activity",side_effect=update_after_read):
                    self.assertEqual(self.client.get(path,headers=headers).status_code,200)
                self.assertEqual(self._last_activity(sid),self.now)
                self.assertEqual(before_activity,[True])

    def test_activity_lock_failure_is_logged_and_next_request_recovers(self):
        sid, headers = self._activity_fixture()
        previous = self.now
        self.now += 75
        path = f"/api/v2/daily-summary?date={business_day()}"
        with self.engine.connect() as writer:
            writer.exec_driver_sql("BEGIN IMMEDIATE")
            with self.assertLogs("app.main",level="WARNING") as warnings:
                self.assertEqual(self.client.get(path,headers=headers).status_code,200)
            self.assertIn("无法更新认证会话活动时间（OperationalError）",warnings.output[0])
            self.assertEqual(self._last_activity(sid),previous)
        self.assertEqual(self.client.get(path,headers=headers).status_code,200)
        self.assertEqual(self._last_activity(sid),self.now)

    def test_concurrent_history_reads_update_activity_without_lock_warnings(self):
        sid, headers = self._activity_fixture()
        self.now += 75
        gate = Barrier(2)
        path = f"/api/v2/daily-summary?date={business_day()}"

        def read():
            with closing(TestClient(self.app,base_url=self.origin)) as client:
                gate.wait(timeout=5)
                return client.get(path,headers=headers).status_code

        with self.assertNoLogs("app.main",level="WARNING"), ThreadPoolExecutor(max_workers=2) as pool:
            requests = [pool.submit(read) for _ in range(2)]
            self.assertEqual([request.result(timeout=10) for request in requests],[200,200])
        self.assertEqual(self._last_activity(sid),self.now)
