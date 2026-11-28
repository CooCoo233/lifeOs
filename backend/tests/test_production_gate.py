import asyncio
import os
import subprocess
import sys
import unittest
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app.core import auth_admission as gate
from scripts import serve_production


class ProductionConfigurationTests(unittest.TestCase):
    def test_production_settings_and_cookie_fail_closed(self):
        with TemporaryDirectory() as directory:
            # This subprocess imports configuration only and does not open SQLite.
            database = f"sqlite:///{Path(directory, 'production.sqlite').as_posix()}"
            env = {
                **os.environ, "PYTHON_DOTENV_DISABLED": "1", "LIFEOS_ENV": "production",
                "DATABASE_URL": database, "SECRET_KEY": token_urlsafe(48),
                "AUTH_TRUSTED_ORIGINS": "https://lifeos.example.test",
                "ACCESS_TOKEN_EXPIRE_MINUTES": "30",
            }
            code = ("from app.core import config as c; "
                    "assert c.AUTH_COOKIE_SECURE and c.AUTH_COOKIE_NAME.startswith('__Host-'); "
                    "assert c.AUTH_COOKIE_PATH == '/'")
            for key, value in (
                ("SECRET_KEY", None), ("SECRET_KEY", "your-secret-key-here-change-in-production"),
                ("SECRET_KEY", "x" * 32 + " "), ("AUTH_TRUSTED_ORIGINS", None),
                ("AUTH_TRUSTED_ORIGINS", "http://lifeos.example.test"),
                ("AUTH_TRUSTED_ORIGINS", "https://lifeos.example.test:bad"),
                ("DATABASE_URL", None), ("DATABASE_URL", "sqlite:///:memory:"),
                ("ACCESS_TOKEN_EXPIRE_MINUTES", "31"),
            ):
                with self.subTest(key=key, absent=value is None):
                    invalid = env.copy()
                    if value is None:
                        del invalid[key]
                    else:
                        invalid[key] = value
                    result = subprocess.run([sys.executable, "-B", "-c", code], env=invalid,
                                            capture_output=True, timeout=15)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(b"ValueError", result.stderr)
                    self.assertNotIn(env["SECRET_KEY"].encode(), result.stderr)
            result = subprocess.run([sys.executable, "-B", "-c", code], env=env,
                                    capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_launcher_requires_production_and_single_worker_tls(self):
        with TemporaryDirectory() as directory:
            cert, key = (Path(directory, name) for name in ("cert.pem", "key.pem"))
            cert.touch()
            key.touch()
            args = ["--cert", str(cert), "--key", str(key)]
            with patch.object(serve_production.uvicorn, "run") as run:
                with patch.dict(os.environ, LIFEOS_ENV="development"), self.assertRaises(SystemExit):
                    serve_production.main(args)
                run.assert_not_called()
                with patch.dict(os.environ, LIFEOS_ENV="production"), patch("app.core.config.AUTH_COOKIE_SECURE", True):
                    self.assertEqual(serve_production.main(args), 0)
                run.assert_called_once_with("app.main:app", host="127.0.0.1", port=8443, workers=1,
                                            proxy_headers=False, ssl_certfile=str(cert), ssl_keyfile=str(key))


class AuthAdmissionTests(unittest.IsolatedAsyncioTestCase):
    async def request(self, app, *, peer="127.0.0.1", scheme="https", path="/api/auth/login",
                      headers=(), chunks=(b"{}",), stall=False):
        responses = []
        messages = iter(enumerate(chunks))

        async def receive():
            if stall:
                await asyncio.sleep(10)
            position, chunk = next(messages)
            return {"type": "http.request", "body": chunk, "more_body": position + 1 < len(chunks)}

        async def send(message):
            responses.append(message)

        await app({"type": "http", "scheme": scheme, "path": path, "method": "POST",
                   "client": (peer, 12345), "headers": list(headers)}, receive, send)
        return responses[0]["status"], dict(responses[0].get("headers", ()))

    async def test_body_limit_checks_declared_and_streamed_sizes_and_deadline(self):
        seen = []

        async def downstream(scope, receive, send):
            seen.append((await receive())["body"])
            await send({"type": "http.response.start", "status": 200})

        app = gate.AuthAdmissionMiddleware(downstream, production=True)
        self.assertEqual((await self.request(app, scheme="http"))[0], 400)
        self.assertEqual((await self.request(app, headers=[(b"content-length", b"20000")]))[0], 413)
        self.assertEqual((await self.request(app, path="/api/auth/register",
                                           chunks=(b"a" * 10000, b"b" * 10000)))[0], 413)
        with patch.object(gate, "BODY_TIMEOUT", 0.01):
            self.assertEqual((await self.request(app, stall=True))[0], 408)
        self.assertEqual((await self.request(app, chunks=(b"{", b"}")))[0], 200)
        self.assertEqual(seen, [b"{}"])
        self.assertEqual(app.in_flight, 0)

    async def test_peer_and_global_windows_and_concurrency(self):
        arrived, release = asyncio.Event(), asyncio.Event()
        seen = 0

        async def downstream(scope, receive, send):
            nonlocal seen
            await receive()
            seen += 1
            if seen == gate.IN_FLIGHT_LIMIT:
                arrived.set()
            await release.wait()
            await send({"type": "http.response.start", "status": 401})

        app = gate.AuthAdmissionMiddleware(downstream, production=True)
        with patch.object(gate, "monotonic", return_value=100) as clock:
            pending = [asyncio.create_task(self.request(app)) for _ in range(gate.IN_FLIGHT_LIMIT)]
            try:
                await asyncio.wait_for(arrived.wait(), 2)
                status, headers = await self.request(app)
                self.assertEqual((status, headers[b"retry-after"]), (429, b"1"))
            finally:
                release.set()
                await asyncio.gather(*pending)
            for _ in range(gate.PEER_LIMIT - gate.IN_FLIGHT_LIMIT):
                self.assertEqual((await self.request(app))[0], 401)
            status, headers = await self.request(app, headers=[(b"x-forwarded-for", b"198.51.100.2")])
            self.assertEqual((status, headers[b"retry-after"]), (429, b"60"))
            for address in range(gate.TOTAL_LIMIT - gate.PEER_LIMIT):
                self.assertEqual((await self.request(app, peer=f"192.0.2.{address + 1}"))[0], 401)
            self.assertEqual((await self.request(app, peer="192.0.2.99"))[0], 429)
            self.assertLessEqual(len(app.attempts), gate.TOTAL_LIMIT)
            clock.return_value += gate.WINDOW_SECONDS
            self.assertEqual((await self.request(app))[0], 401)
