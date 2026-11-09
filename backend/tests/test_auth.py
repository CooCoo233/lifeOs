import unittest
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe

import jwt
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.config import ACCESS_TOKEN_EXPIRE_MINUTES, ALGORITHM, SECRET_KEY
from app.core.security import create_access_token, hash_password, verify_password
from app.db.database import Base, get_db
from app.main import app
from app.models import User


class AuthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        cls.engine = engine
        cls.addClassCleanup(engine.dispose)
        Base.metadata.create_all(engine)

        cls.password = token_urlsafe(24)
        with Session(engine) as db:
            user = User(username="test_user", password_hash=hash_password(cls.password))
            db.add(user)
            db.flush()
            cls.user_id = user.id
            db.commit()

        def get_test_db() -> Iterator[Session]:
            with Session(engine) as db:
                yield db

        app.dependency_overrides[get_db] = get_test_db
        cls.addClassCleanup(app.dependency_overrides.pop, get_db)
        # 测试已初始化内存数据库，无需触发应用的本地数据库初始化。
        cls.client = TestClient(app)
        cls.addClassCleanup(cls.client.close)

    def test_login_returns_signed_token_for_the_user(self) -> None:
        started_at = int(datetime.now(UTC).timestamp())
        response = self.client.post(
            "/api/auth/login",
            json={"username": "test_user", "password": self.password},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        body = response.json()
        self.assertEqual(set(body), {"access_token", "token_type"})
        self.assertEqual(body["token_type"], "bearer")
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
        self.assertEqual(response.json(), {"id": self.user_id, "username": "test_user"})

    def test_me_requires_bearer_credentials(self) -> None:
        for headers in ({}, {"Authorization": "Basic example"}):
            with self.subTest(headers=headers):
                response = self.client.get("/api/auth/me", headers=headers)

                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")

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

    def test_me_rejects_valid_token_for_missing_user(self) -> None:
        token = create_access_token(2**63 - 1)
        response = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")

    def test_register_stores_password_hash_and_allows_login(self) -> None:
        username = "new_user"
        password = token_urlsafe(24)
        response = self.client.post(
            "/api/auth/register",
            json={"username": username, "password": password, "confirm_password": password},
        )

        self.assertEqual(response.status_code, 201)
        with Session(self.engine) as db:
            saved = db.scalars(select(User).where(User.username == username)).one()
            self.assertEqual(response.json(), {"id": saved.id, "username": username})
            self.assertNotEqual(saved.password_hash, password)
            self.assertTrue(verify_password(password, saved.password_hash))

        login = self.client.post(
            "/api/auth/login", json={"username": username, "password": password},
        )
        self.assertEqual(login.status_code, 200)

    def test_register_rejects_mismatched_passwords_without_creating_user(self) -> None:
        username = "mismatched_user"
        response = self.client.post(
            "/api/auth/register",
            json={
                "username": username,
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
