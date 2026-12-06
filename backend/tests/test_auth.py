import unittest
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe
from unittest.mock import patch

import jwt
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.config import ACCESS_TOKEN_EXPIRE_MINUTES, ALGORITHM, SECRET_KEY
from app.core.security import create_access_token, hash_password, verify_password
from app.db.database import Base, create_db_engine, get_db, init_db
from app.main import app
from app.models import AuthSession, User
from tests.access_tokens import issue_access_token


class AuthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.password = token_urlsafe(24)
        cls.password_hash = hash_password(cls.password)

    def setUp(self) -> None:
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        self.engine = engine
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)

        with Session(engine) as db:
            user = User(username="test_user", password_hash=self.password_hash)
            db.add(user)
            db.flush()
            self.user_id = user.id
            db.commit()

        def get_test_db() -> Iterator[Session]:
            with Session(engine) as db:
                yield db

        app.dependency_overrides[get_db] = get_test_db
        self.addCleanup(app.dependency_overrides.pop, get_db)
        # 测试已初始化内存数据库，无需触发应用的本地数据库初始化。
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_login_returns_signed_token_for_the_user(self) -> None:
        started_at = int(datetime.now(UTC).timestamp())
        response = self.client.post(
            "/api/auth/login",
            json={"username": "test_user", "password": self.password},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        body = response.json()
        self.assertEqual(set(body), {"access_token", "token_type", "user"})
        self.assertEqual(body["token_type"], "bearer")
        self.assertEqual(body["user"], {"id": self.user_id, "username": "test_user", "nickname": "test_user"})
        claims = jwt.decode(
            body["access_token"],
            SECRET_KEY,
            algorithms=[ALGORITHM],
            options={"require": ["sub", "exp"]},
        )
        self.assertEqual(claims["sub"], str(self.user_id))
        lifetime = ACCESS_TOKEN_EXPIRE_MINUTES * 60
        self.assertLessEqual(started_at + lifetime, claims["exp"])
        self.assertLessEqual(claims["exp"], int(datetime.now(UTC).timestamp()) + lifetime)

    def test_wrong_password_and_unknown_user_have_the_same_response(self) -> None:
        for username, password in [
            ("test_user", token_urlsafe(24)),
            ("missing_user", self.password),
        ]:
            with self.subTest(username=username):
                response = self.client.post(
                    "/api/auth/login",
                    json={"username": username, "password": password},
                )

                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")
                self.assertEqual(response.json(), {"detail": "用户名或密码错误"})

    def test_login_hash_work_is_independent_of_account_existence(self):
        from app.services.auth import _dummy_password_hash

        with patch("app.services.auth.verify_password", wraps=verify_password) as verify:
            for username in ("test_user", "missing_user"):
                response = self.client.post("/api/auth/login", json={"username": username, "password": "incorrect"})
                self.assertEqual(response.status_code, 401)
            self.assertEqual([call.args for call in verify.call_args_list],
                             [("incorrect", self.password_hash), ("incorrect", _dummy_password_hash)])
            self.assertEqual(self.password_hash.split("$")[1:4], _dummy_password_hash.split("$")[1:4])

    def test_oversize_auth_payload_and_password_stop_before_hashing(self):
        with patch("app.routers.auth.authenticate_user") as authenticate, patch("app.routers.auth.register_user") as register:
            self.assertEqual(self.client.post("/api/auth/login", json={
                "username": "test_user", "password": "x" * 1025,
            }).status_code, 422)
            self.assertEqual(self.client.post("/api/auth/register", json={
                "username": "new", "nickname": "New", "password": "x", "confirm_password": "x" * 1025,
            }).status_code, 422)
            rejected = self.client.post("/api/auth/login", content=b"x" * 16385)
            self.assertEqual(rejected.status_code, 413)
            self.assertEqual(rejected.headers["Cache-Control"], "no-store")
            authenticate.assert_not_called()
            register.assert_not_called()

    def test_invalid_request_does_not_echo_the_password(self) -> None:
        response = self.client.post("/api/auth/login", json={"password": self.password})

        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json(), {"detail": "登录参数无效"})

    def test_me_returns_only_public_fields_for_a_login_token(self) -> None:
        login = self.client.post(
            "/api/auth/login", json={"username": "test_user", "password": self.password},
        )
        self.assertEqual(login.status_code, 200)
        token = login.json()["access_token"]

        response = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(response.json(), {"id": self.user_id, "username": "test_user", "nickname": "test_user"})

    def test_me_requires_bearer_credentials(self) -> None:
        for headers in ({}, {"Authorization": "Basic example"}):
            with self.subTest(headers=headers):
                response = self.client.get("/api/auth/me", headers=headers)

                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")

    def test_me_restores_session_in_a_fresh_client_using_only_the_token(self) -> None:
        login = self.client.post(
            "/api/auth/login", json={"username": "test_user", "password": self.password},
        )
        self.assertEqual(login.status_code, 200)
        self.assertNotIn("Set-Cookie", login.headers)
        session = login.json()

        fresh_client = TestClient(app)
        self.addCleanup(fresh_client.close)
        self.assertEqual(fresh_client.get("/api/auth/me").status_code, 401)
        response = fresh_client.get(
            "/api/auth/me", headers={"Authorization": f"Bearer {session['access_token']}"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(response.json(), session["user"])

    def test_me_rejects_invalid_tokens(self) -> None:
        now = datetime.now(UTC)
        future = now + timedelta(minutes=5)
        subject = str(self.user_id)
        valid_claims = {"sub": subject, "exp": future}
        cases = {
            "malformed": "invalid-token",
            "wrong_signature": jwt.encode(valid_claims, token_urlsafe(32), algorithm=ALGORITHM),
            "expired": jwt.encode(
                {"sub": subject, "exp": now - timedelta(seconds=1)}, SECRET_KEY, algorithm=ALGORITHM,
            ),
            "missing_exp": jwt.encode({"sub": subject}, SECRET_KEY, algorithm=ALGORITHM),
            "missing_sub": jwt.encode({"exp": future}, SECRET_KEY, algorithm=ALGORITHM),
            "invalid_user_id": jwt.encode(
                {"sub": str(2**63), "exp": future}, SECRET_KEY, algorithm=ALGORITHM,
            ),
        }
        for label, token in cases.items():
            with self.subTest(case=label):
                response = self.client.get(
                    "/api/auth/me", headers={"Authorization": f"Bearer {token}"},
                )

                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")

    def test_create_access_token_rejects_a_missing_session_id(self) -> None:
        with self.assertRaises(TypeError):
            create_access_token(self.user_id)
        for session_id in (None, "", "not-a-session"):
            with self.subTest(session_id=session_id):
                with self.assertRaises(ValueError):
                    create_access_token(self.user_id, session_id=session_id)

    def test_session_token_authorizes_until_that_session_is_revoked(self) -> None:
        with Session(self.engine) as db, db.begin():
            token = issue_access_token(db, self.user_id)
        claims = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        self.assertRegex(claims["sid"], r"^[0-9a-f]{32}$")
        headers = {"Authorization": f"Bearer {token}"}
        self.assertEqual(self.client.get("/api/auth/me", headers=headers).status_code, 200)
        with Session(self.engine) as db, db.begin():
            db.get(AuthSession, claims["sid"]).revoked_at = int(datetime.now(UTC).timestamp())
        self.assertEqual(self.client.get("/api/auth/me", headers=headers).status_code, 401)

    def test_me_rejects_valid_token_for_missing_user(self) -> None:
        token = create_access_token(2**63 - 1, session_id="a" * 32)
        response = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")

    def test_register_stores_password_hash_and_allows_login(self) -> None:
        username = "new_user"
        password = token_urlsafe(24)
        response = self.client.post(
            "/api/auth/register",
            json={"username": username, "nickname": "  小树  ", "password": password, "confirm_password": password},
        )

        self.assertEqual(response.status_code, 201)
        with Session(self.engine) as db:
            saved = db.scalars(select(User).where(User.username == username)).one()
            self.assertEqual(response.json(), {"id": saved.id, "username": username, "nickname": "小树"})
            self.assertEqual(saved.nickname, "小树")
            self.assertNotEqual(saved.password_hash, password)
            self.assertTrue(verify_password(password, saved.password_hash))

        login = self.client.post(
            "/api/auth/login", json={"username": username, "password": password},
        )
        self.assertEqual(login.status_code, 200)
        self.assertEqual(login.json()["user"]["nickname"], "小树")
        token = login.json()["access_token"]
        current = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(current.json(), response.json())

    def test_same_nickname_has_distinct_internal_identifiers(self) -> None:
        usernames = ["first_same_nickname", "second_same_nickname"]
        for username in usernames:
            response = self.client.post(
                "/api/auth/register",
                json={
                    "username": username,
                    "nickname": "同名用户",
                    "password": self.password,
                    "confirm_password": self.password,
                },
            )
            self.assertEqual(response.status_code, 201)
            self.assertEqual(set(response.json()), {"id", "username", "nickname"})

        with Session(self.engine) as db:
            users = db.scalars(select(User).where(User.username.in_(usernames))).all()
            self.assertEqual(len(users), 2)
            self.assertEqual({user.nickname for user in users}, {"同名用户"})
            self.assertEqual({user.nickname_identifier for user in users}, {f"同名用户#{user.id}" for user in users})

    def test_register_rejects_blank_or_long_nicknames(self) -> None:
        for nickname in ("  ", "树" * 31):
            with self.subTest(nickname=nickname):
                response = self.client.post(
                    "/api/auth/register",
                    json={
                        "username": "invalid_nickname",
                        "nickname": nickname,
                        "password": self.password,
                        "confirm_password": self.password,
                    },
                )
                self.assertEqual(response.status_code, 422)
                self.assertEqual(response.json(), {"detail": "注册参数无效"})

    def test_register_rejects_mismatched_passwords_without_creating_user(self) -> None:
        username = "mismatched_user"
        response = self.client.post(
            "/api/auth/register",
            json={
                "username": username,
                "nickname": "小树",
                "password": self.password,
                "confirm_password": token_urlsafe(24),
            },
        )

        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json(), {"detail": "两次输入的密码不一致"})
        with Session(self.engine) as db:
            self.assertIsNone(db.scalar(select(User).where(User.username == username)))

    def test_register_rejects_duplicate_username_without_changing_password(self) -> None:
        other_password = token_urlsafe(24)
        response = self.client.post(
            "/api/auth/register",
            json={
                "username": "test_user",
                "nickname": "小树",
                "password": other_password,
                "confirm_password": other_password,
            },
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json(), {"detail": "用户名已存在"})
        with Session(self.engine) as db:
            saved = db.scalars(select(User).where(User.username == "test_user")).one()
            self.assertTrue(verify_password(self.password, saved.password_hash))

    def test_register_requires_all_fields_without_echoing_passwords(self) -> None:
        payload = {
            "username": "incomplete_user",
            "nickname": "小树",
            "password": self.password,
            "confirm_password": self.password,
        }
        for missing in payload:
            with self.subTest(missing=missing):
                response = self.client.post(
                    "/api/auth/register",
                    json={key: value for key, value in payload.items() if key != missing},
                )

                self.assertEqual(response.status_code, 422)
                self.assertEqual(response.json(), {"detail": "注册参数无效"})

    def test_init_db_upgrades_legacy_user_table_in_place(self) -> None:
        engine = create_db_engine("sqlite://")
        self.addCleanup(engine.dispose)
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "CREATE TABLE users (id INTEGER PRIMARY KEY, username VARCHAR(50) NOT NULL UNIQUE, "
                "password_hash VARCHAR(255) NOT NULL, created_at DATETIME, updated_at DATETIME)"
            )
            connection.exec_driver_sql("INSERT INTO users VALUES (7, 'legacy', 'test-hash', NULL, NULL)")

        with patch("app.db.database.engine", engine):
            init_db()
            init_db()

        with Session(engine) as db:
            legacy = db.get(User, 7)
            self.assertIsNotNone(legacy)
            self.assertEqual(legacy.password_hash, "test-hash")
            self.assertIsNone(legacy.nickname)
            self.assertEqual(legacy.display_name, "legacy")
            self.assertEqual(legacy.nickname_identifier, "legacy#7")
