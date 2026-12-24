"""Open-Meteo weather proxy: manual city, backend cache, honest stale.

Rules (Claude review 2026-12-24): Asia/Shanghai explicit, daily matched by
date string, fresh cache 60m, stale current <=2h / forecast <=12h,
negative cache 5m, manual refresh within 10m returns cache, no retry on
the request path, coordinates coarse 0.1 degree, never logged.
"""

import json
import threading
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.models.weather import WeatherSetting
from app.schemas.weather import (
    CityCandidate, WeatherCity, WeatherCurrent, WeatherDay, WeatherResponse,
    WeatherSettingsUpdate,
)

TIMEZONE = "Asia/Shanghai"
FRESH = timedelta(minutes=60)
STALE_CURRENT = timedelta(hours=2)
STALE_FORECAST = timedelta(hours=12)
NEGATIVE = timedelta(minutes=5)
REFRESH_COOLDOWN = timedelta(minutes=10)



# Open-Meteo Chinese geocoding is unreliable for some major cities
# (长沙/青岛/大连 wrong first hit, 厦门 empty in 2026-12-24 live test),
# so common cities are preset and matched first; candidates still show
# province/city for confirmation.
PRESET_CITIES = [
    ("北京", "北京市", "北京市", 39.9, 116.4), ("上海", "上海市", "上海市", 31.2, 121.5),
    ("广州", "广东", "广州市", 23.1, 113.3), ("深圳", "广东", "深圳市", 22.5, 114.1),
    ("杭州", "浙江", "杭州市", 30.3, 120.2), ("南京", "江苏", "南京市", 32.1, 118.8),
    ("成都", "四川", "成都市", 30.7, 104.1), ("武汉", "湖北", "武汉市", 30.6, 114.3),
    ("西安", "陕西", "西安市", 34.3, 108.9), ("重庆", "重庆市", "重庆市", 29.6, 106.5),
    ("天津", "天津市", "天津市", 39.1, 117.2), ("苏州", "江苏", "苏州市", 31.3, 120.6),
    ("长沙", "湖南", "长沙市", 28.2, 112.9), ("郑州", "河南", "郑州市", 34.8, 113.6),
    ("青岛", "山东", "青岛市", 36.1, 120.4), ("大连", "辽宁", "大连市", 38.9, 121.6),
    ("厦门", "福建", "厦门市", 24.5, 118.1), ("昆明", "云南", "昆明市", 25.0, 102.7),
    ("哈尔滨", "黑龙江", "哈尔滨市", 45.8, 126.5), ("乌鲁木齐", "新疆", "乌鲁木齐市", 43.8, 87.6),
    ("沈阳", "辽宁", "沈阳市", 41.8, 123.4), ("济南", "山东", "济南市", 36.7, 117.0),
    ("合肥", "安徽", "合肥市", 31.9, 117.3), ("福州", "福建", "福州市", 26.1, 119.3),
    ("南昌", "江西", "南昌市", 28.7, 115.9), ("太原", "山西", "太原市", 37.9, 112.5),
    ("石家庄", "河北", "石家庄市", 38.0, 114.5), ("长春", "吉林", "长春市", 43.9, 125.3),
    ("南宁", "广西", "南宁市", 22.8, 108.4), ("贵阳", "贵州", "贵阳市", 26.6, 106.6),
    ("兰州", "甘肃", "兰州市", 36.1, 103.8), ("海口", "海南", "海口市", 20.0, 110.3),
    ("呼和浩特", "内蒙古", "呼和浩特市", 40.8, 111.7), ("银川", "宁夏", "银川市", 38.5, 106.3),
    ("西宁", "青海", "西宁市", 36.6, 101.8), ("拉萨", "西藏", "拉萨市", 29.7, 91.1),
    ("宁波", "浙江", "宁波市", 29.9, 121.5), ("无锡", "江苏", "无锡市", 31.6, 120.3),
    ("东莞", "广东", "东莞市", 23.0, 113.8), ("佛山", "广东", "佛山市", 23.0, 113.1),
]

PROVINCE_ABBR = {
    "北京": "京", "天津": "津", "上海": "沪", "重庆": "渝", "河北": "冀", "山西": "晋",
    "辽宁": "辽", "吉林": "吉", "黑龙江": "黑", "江苏": "苏", "浙江": "浙", "安徽": "皖",
    "福建": "闽", "江西": "赣", "山东": "鲁", "河南": "豫", "湖北": "鄂", "湖南": "湘",
    "广东": "粤", "海南": "琼", "四川": "川", "贵州": "黔", "云南": "滇", "陕西": "陕",
    "甘肃": "甘", "青海": "青", "台湾": "台", "内蒙古": "蒙", "广西": "桂", "西藏": "藏",
    "宁夏": "宁", "新疆": "新", "香港": "港", "澳门": "澳",
}

def _strip_suffix(value: str | None) -> str:
    text = (value or "").strip()
    for suffix in ("特别行政区", "自治区", "省", "市"):
        if text.endswith(suffix) and len(text) > len(suffix):
            return text[: -len(suffix)]
    return text

def city_display_name(name: str, admin1: str | None, admin2: str | None,
                      admin3: str | None = None) -> str:
    """县/区级显示：直辖市 渝-重庆-酉阳，普通省 湘-长沙-天心区；市级 湘-长沙。"""
    province = _strip_suffix(admin1)
    abbr = PROVINCE_ABBR.get(province, province)
    city = _strip_suffix(admin2) or _strip_suffix(name)
    district = (admin3 or "").strip() or name.strip()
    parts = [abbr, city]
    if district and district != city and district != province:
        parts.append(district)
    return "-".join(part for part in parts if part)

# 常用县/区预置：Open-Meteo 中文搜区县常无结果/错位（如天心区、酉阳），
# 先给常用城市的代表区县 + Coo 举例的酉阳/天心区，坐标粗化 0.1°。
PRESET_DISTRICTS = [
    ("朝阳区", "北京市", "北京市", 39.9, 116.5), ("海淀区", "北京市", "北京市", 40.0, 116.3),
    ("浦东新区", "上海市", "上海市", 31.2, 121.5), ("天河区", "广东", "广州市", 23.1, 113.4),
    ("南山区", "广东", "深圳市", 22.5, 113.9), ("西湖区", "浙江", "杭州市", 30.3, 120.1),
    ("武侯区", "四川", "成都市", 30.6, 104.0), ("玄武区", "江苏", "南京市", 32.1, 118.8),
    ("江汉区", "湖北", "武汉市", 30.6, 114.3), ("雁塔区", "陕西", "西安市", 34.2, 108.9),
    ("渝中区", "重庆市", "重庆市", 29.6, 106.6), ("酉阳", "重庆市", "重庆市", 28.8, 108.8),
    ("天心区", "湖南", "长沙市", 28.1, 113.0), ("岳麓区", "湖南", "长沙市", 28.2, 112.9),
]

class WeatherUnavailable(Exception):
    pass


def _get_json(url: str) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": "LifeOS/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=3) as response:
            return json.loads(response.read(1_000_000))
    except Exception:
        raise WeatherUnavailable from None


def _fetch_geocode(query: str) -> dict:
    params = urllib.parse.urlencode(
        {"name": query, "count": 10, "language": "zh", "format": "json"})
    return _get_json(f"https://geocoding-api.open-meteo.com/v1/search?{params}")


def _fetch_forecast(latitude: float, longitude: float) -> dict:
    params = urllib.parse.urlencode({
        "latitude": latitude, "longitude": longitude,
        "current": "temperature_2m,weather_code,is_day",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "timezone": TIMEZONE, "forecast_days": 7,
    })
    return _get_json(f"https://api.open-meteo.com/v1/forecast?{params}")


def coarse(value: float) -> float:
    return round(value, 1)


class WeatherService:
    def __init__(self, fetch_forecast: Callable = _fetch_forecast,
                 fetch_geocode: Callable = _fetch_geocode,
                 clock: Callable[[], datetime] = lambda: datetime.now(UTC)) -> None:
        self._fetch_forecast = fetch_forecast
        self._fetch_geocode = fetch_geocode
        self._clock = clock
        self._lock = threading.Lock()
        self._cache: dict[tuple[float, float], tuple[datetime, dict]] = {}
        self._negative: dict[tuple[float, float], datetime] = {}

    def search_cities(self, query: str) -> list[CityCandidate]:
        try:
            raw = self._fetch_geocode(query.strip())
        except WeatherUnavailable:
            return []
        query = query.strip()
        cities = [CityCandidate(name=n, admin1=a1, admin2=a2, admin3=n if district else None,
                                latitude=lat, longitude=lon, timezone=TIMEZONE,
                                display_name=city_display_name(n, a1, a2))
                  for district, rows in ((True, PRESET_DISTRICTS), (False, PRESET_CITIES))
                  for n, a1, a2, lat, lon in rows
                  if query in n or n in query or query in a2]
        seen = {(c.name, c.admin1) for c in cities}
        for item in raw.get("results") or []:
            if item.get("country_code") != "CN":
                continue
            if (str(item.get("name")), item.get("admin1")) in seen:
                continue
            try:
                cities.append(CityCandidate(
                    name=str(item["name"]), admin1=item.get("admin1"),
                    admin2=item.get("admin2"), admin3=item.get("admin3"),
                    admin4=item.get("admin4"),
                    display_name=city_display_name(str(item["name"]), item.get("admin1"),
                                                   item.get("admin2"), item.get("admin3")),
                    latitude=coarse(float(item["latitude"])),
                    longitude=coarse(float(item["longitude"])), timezone=TIMEZONE))
            except (KeyError, TypeError, ValueError):
                continue
        return cities[:8]

    def save_settings(self, db: Session, user_id: int, data: WeatherSettingsUpdate) -> WeatherResponse:
        db.rollback()
        with db.begin():
            row = db.get(WeatherSetting, user_id)
            if row is None:
                row = WeatherSetting(user_id=user_id, timezone=TIMEZONE)
                db.add(row)
            row.enabled = data.enabled
            row.updated_at = self._clock()
            if data.enabled and data.city_name and data.latitude is not None and data.longitude is not None:
                row.city_name = data.admin3 or data.city_name
                row.admin1, row.admin2 = data.admin1, data.admin2
                row.latitude, row.longitude = coarse(data.latitude), coarse(data.longitude)
            else:  # disabled or incomplete: delete coordinates
                row.enabled = False
                row.city_name = row.admin1 = row.admin2 = None
                row.latitude = row.longitude = None
        return self.read(db, user_id)

    def read(self, db: Session, user_id: int, *, refresh: bool = False) -> WeatherResponse:
        row = db.get(WeatherSetting, user_id)
        if row is None:
            return WeatherResponse(status="unselected")
        if not row.enabled or row.latitude is None or row.longitude is None or not row.city_name:
            return WeatherResponse(status="disabled")
        city = WeatherCity(name=row.city_name, admin1=row.admin1, admin2=row.admin2,
                           display_name=city_display_name(row.city_name, row.admin1, row.admin2))
        key = (row.latitude, row.longitude)
        now = self._clock()
        with self._lock:  # single-flight per process (single worker)
            cached = self._cache.get(key)
            age = now - cached[0] if cached else None
            fresh = cached is not None and age <= FRESH
            if refresh and cached is not None and age <= REFRESH_COOLDOWN:
                fresh = True
            negative = key in self._negative and now - self._negative[key] <= NEGATIVE
            if not fresh and not negative:
                try:
                    payload = self._fetch_forecast(*key)
                    self._cache[key] = (now, payload)
                    self._negative.pop(key, None)
                    cached, age, fresh = (now, payload), timedelta(0), True
                except WeatherUnavailable:
                    self._negative[key] = now
            if cached is None or age > STALE_FORECAST:
                return WeatherResponse(status="unavailable", city=city)
            fetched_at, payload = cached
            return self._normalize(city, payload, fetched_at, stale=not fresh, age=age)

    @staticmethod
    def _normalize(city: WeatherCity, payload: dict, fetched_at: datetime,
                   *, stale: bool, age: timedelta) -> WeatherResponse:
        try:
            daily_raw = payload["daily"]
            daily = []
            for index, day in enumerate(daily_raw["time"]):
                daily.append(WeatherDay(
                    date=str(day), code=int(daily_raw["weather_code"][index]),
                    temp_max=float(daily_raw["temperature_2m_max"][index]),
                    temp_min=float(daily_raw["temperature_2m_min"][index]),
                    precip_prob=(daily_raw.get("precipitation_probability_max") or [None] * 99)[index]))
            current = None
            if age <= STALE_CURRENT:
                raw = payload["current"]
                current = WeatherCurrent(temperature=float(raw["temperature_2m"]),
                                         code=int(raw["weather_code"]),
                                         is_day=bool(raw.get("is_day", 1)))
        except (KeyError, TypeError, ValueError, IndexError):
            return WeatherResponse(status="unavailable", city=city)
        return WeatherResponse(
            status="ready", city=city, current=current, daily=daily,
            updated_at=fetched_at.astimezone(UTC).isoformat(), stale=stale)
