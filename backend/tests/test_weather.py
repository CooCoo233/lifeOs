import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from tests.access_tokens import issue_access_token
from app.db.database import create_db_engine
from app.main import create_app
from app.models import User
from app.routers.weather import get_weather_service
from app.services.weather import WeatherService, WeatherUnavailable
from tests.run_isolated import prepare_fixture

NOW = datetime(2026, 12, 24, 6, 0, tzinfo=UTC)  # 14:00 Shanghai

FORECAST = {
    "current": {"temperature_2m": 12.4, "weather_code": 3, "is_day": 1},
    "daily": {
        "time": ["2026-12-24", "2026-12-25"],
        "weather_code": [3, 61],
        "temperature_2m_max": [11.0, 9.0],
        "temperature_2m_min": [3.0, 2.0],
        "precipitation_probability_max": [10, 80],
    },
}
GEO = {"results": [
    {"name": "杭州", "admin1": "浙江省", "admin2": "杭州市", "latitude": 30.29, "longitude": 120.16,
     "country_code": "CN", "timezone": "Asia/Shanghai"},
    {"name": "杭州", "admin1": "安徽省", "admin2": "某市", "latitude": 30.1, "longitude": 117.1,
     "country_code": "CN", "timezone": "Asia/Shanghai"},
    {"name": "Hangzhou", "admin1": "X", "latitude": 1, "longitude": 2, "country_code": "US"},
]}


class WeatherTests(unittest.TestCase):
    def setUp(self) -> None:
        work = TemporaryDirectory(prefix="lifeos-weather-")
        self.addCleanup(work.cleanup)
        self.path = Path(work.name, "w.sqlite").resolve()
        self.engine = create_db_engine(f"sqlite:///{self.path.as_posix()}")
        self.addCleanup(self.engine.dispose)
        prepare_fixture(self.engine, self.path)
        with Session(self.engine) as db, db.begin():
            users = [User(username=n, password_hash="x") for n in ("wa", "wb")]
            db.add_all(users); db.flush()
            self.a, self.b = ({"Authorization": f"Bearer {issue_access_token(db, u.id)}"} for u in users)
        self.now = NOW
        self.forecast_calls = 0
        self.fail = False
        def fetch_forecast(lat, lon):
            self.forecast_calls += 1
            if self.fail:
                raise WeatherUnavailable
            return FORECAST
        self.service = WeatherService(fetch_forecast=fetch_forecast,
                                      fetch_geocode=lambda q: GEO, clock=lambda: self.now)
        self.enterContext(patch.multiple("app.db.database", engine=self.engine,
                                         SessionLocal=sessionmaker(bind=self.engine)))
        self.app = create_app()
        self.app.dependency_overrides[get_weather_service] = lambda: self.service
        self.client = self.enterContext(TestClient(self.app))

    def select(self, headers=None):
        return self.client.put("/api/weather/settings", headers=headers or self.a, json={
            "enabled": True, "city_name": "杭州", "admin1": "浙江省", "admin2": "杭州市",
            "latitude": 30.29, "longitude": 120.16})

    def test_auth_unselected_and_city_search_with_province(self) -> None:
        self.assertEqual(self.client.get("/api/weather").status_code, 401)
        body = self.client.get("/api/weather", headers=self.a).json()
        self.assertEqual(body["status"], "unselected")
        cities = self.client.get("/api/weather/cities", headers=self.a, params={"q": "杭州"}).json()["cities"]
        self.assertEqual((cities[0]["admin1"], cities[0]["admin2"]), ("浙江", "杭州市"))  # preset first
        self.assertIn(("安徽省", "某市"), [(c["admin1"], c["admin2"]) for c in cities])
        self.assertEqual(cities[0]["latitude"], 30.3)  # coarse 0.1

    def test_district_candidate_display_name_and_save(self) -> None:
        self.service._fetch_geocode = lambda q: {"results": [
            {"name": "天心区", "admin1": "湖南", "admin2": "长沙市", "admin3": "天心区",
             "latitude": 28.11, "longitude": 112.99, "country_code": "CN"}]}
        cities = self.client.get("/api/weather/cities", headers=self.a, params={"q": "天心区"}).json()["cities"]
        self.assertEqual(cities[0]["display_name"], "湘-长沙-天心区")
        self.assertEqual(cities[0]["admin3"], "天心区")
        body = self.client.put("/api/weather/settings", headers=self.a, json={
            "enabled": True, "city_name": "酉阳", "admin1": "重庆市", "admin2": "重庆市",
            "latitude": 28.8, "longitude": 108.8}).json()
        self.assertEqual(body["city"]["display_name"], "渝-重庆-酉阳")

    def test_settings_isolated_cache_and_attribution(self) -> None:
        self.assertEqual(self.select().status_code, 200)
        body = self.client.get("/api/weather", headers=self.a).json()
        self.assertEqual(body["status"], "ready")
        self.assertEqual(body["current"]["temperature"], 12.4)
        self.assertEqual(body["daily"][0]["date"], "2026-12-24")
        self.assertIn("Open-Meteo", body["attribution"])
        self.assertEqual(self.client.get("/api/weather", headers=self.b).json()["status"], "unselected")
        self.now += timedelta(minutes=30)
        self.client.get("/api/weather", headers=self.a)
        self.assertEqual(self.forecast_calls, 1)  # 60m cache
        # manual refresh within 10m of fetch returns cache
        self.now = NOW + timedelta(minutes=5)
        self.client.post("/api/weather/refresh", headers=self.a)
        self.assertEqual(self.forecast_calls, 1)

    def test_stale_limits_and_negative_cache(self) -> None:
        self.select(); self.client.get("/api/weather", headers=self.a)
        self.fail = True
        self.now = NOW + timedelta(hours=3)  # past fresh, current stale >2h
        body = self.client.get("/api/weather", headers=self.a).json()
        self.assertTrue(body["stale"]); self.assertIsNone(body["current"])
        self.assertEqual(len(body["daily"]), 2)  # forecast stale ok
        calls = self.forecast_calls
        self.client.get("/api/weather", headers=self.a)
        self.assertEqual(self.forecast_calls, calls)  # negative cache 5m
        self.now = NOW + timedelta(hours=13)
        body = self.client.get("/api/weather", headers=self.a).json()
        self.assertEqual(body["status"], "unavailable")

    def test_disable_deletes_coordinates(self) -> None:
        self.select()
        body = self.client.put("/api/weather/settings", headers=self.a, json={"enabled": False}).json()
        self.assertEqual(body["status"], "disabled"); self.assertIsNone(body["city"])
        with Session(self.engine) as db:
            from sqlalchemy import text
            row = db.execute(text("SELECT latitude, longitude, city_name FROM weather_settings")).one()
            self.assertEqual(tuple(row), (None, None, None))


if __name__ == "__main__":
    unittest.main()
