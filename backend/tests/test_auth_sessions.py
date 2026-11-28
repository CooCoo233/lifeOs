import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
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
from app.services.auth_sessions import record_activity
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

    def post_cookie(self, endpoint, token):
        with closing(TestClient(self.app, base_url=self.origin)) as client:
            client.cookies.set(AUTH_COOKIE_NAME, token)
            return client.post(f"/api/auth/{endpoint}", headers=self.headers)

    def claims(self, response):
        return jwt.decode(response.json()["access_token"], SECRET_KEY, algorithms=[ALGORITHM])

    def bearer(self, response):
        return {"Authorization": "Bearer " + response.json()["access_token"]}

    def logout(self, *, authorization=None, cookie=None, expected=None):
        headers = self.headers.copy()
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

    def test_refresh_replay_revokes_only_its_family_and_bearers(self):
        login = self.login()
        old = self.cookie(login)
        with closing(TestClient(self.app, base_url=self.origin)) as other:
            second = self.login(client=other, account="second")
            rotated = self.refresh()
            self.assertEqual(self.post_cookie("refresh", old).status_code, 409)
            self.now += 5
            replay = self.post_cookie("refresh", old)
            self.assertEqual(replay.status_code, 401)
            self.assertNotIn("set-cookie", replay.headers)
            self.assertEqual(self.refresh().status_code, 401)
            self.assertEqual(self.client.get("/api/auth/me", headers=self.bearer(rotated)).status_code, 401)
            self.assertEqual(other.get("/api/auth/me", headers=self.bearer(second)).json()["username"], "second")
            self.assertEqual(self.refresh(client=other).status_code, 200)

    def test_concurrent_refresh_has_one_winner(self):
        old = self.cookie(self.login())
        barrier = Barrier(2)

        def rotate(_):
            barrier.wait(timeout=5)
            return self.post_cookie("refresh", old)

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = sorted(pool.map(rotate, range(2)), key=lambda response: response.status_code)
        self.assertEqual([response.status_code for response in responses], [200, 409])
        self.assertNotIn("set-cookie", responses[1].headers)
        self.assertEqual(self.post_cookie("refresh", self.cookie(responses[0])).status_code, 200)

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
