from pydantic import BaseModel, ConfigDict, Field


class CityCandidate(BaseModel):
    name: str
    admin1: str | None = None
    admin2: str | None = None
    admin3: str | None = None
    admin4: str | None = None
    display_name: str = ""
    latitude: float
    longitude: float
    timezone: str = "Asia/Shanghai"


class CitySearchResponse(BaseModel):
    cities: list[CityCandidate]


class WeatherSettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool
    city_name: str | None = Field(default=None, max_length=60)
    admin1: str | None = Field(default=None, max_length=60)
    admin2: str | None = Field(default=None, max_length=60)
    admin3: str | None = Field(default=None, max_length=60)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)


class WeatherCity(BaseModel):
    name: str
    admin1: str | None = None
    admin2: str | None = None
    admin3: str | None = None
    display_name: str = ""


class WeatherCurrent(BaseModel):
    temperature: float
    code: int
    is_day: bool


class WeatherDay(BaseModel):
    date: str
    code: int
    temp_max: float
    temp_min: float
    precip_prob: int | None = None


class WeatherResponse(BaseModel):
    status: str  # unselected | disabled | ready | unavailable
    city: WeatherCity | None = None
    current: WeatherCurrent | None = None
    daily: list[WeatherDay] = []
    updated_at: str | None = None
    stale: bool = False
    attribution: str = "天气数据 Open-Meteo.com"
