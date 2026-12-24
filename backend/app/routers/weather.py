from fastapi import APIRouter, Depends, Query

from app.dependencies import CurrentUser, Database, no_store
from app.schemas.common import ErrorResponse
from app.schemas.weather import CitySearchResponse, WeatherResponse, WeatherSettingsUpdate
from app.services.weather import WeatherService

router = APIRouter(prefix="/weather", tags=["weather"], dependencies=[Depends(no_store)],
                   responses={401: {"model": ErrorResponse}})

_service = WeatherService()


def get_weather_service() -> WeatherService:
    return _service


@router.get("")
def read_weather(user: CurrentUser, db: Database,
                 service: WeatherService = Depends(get_weather_service)) -> WeatherResponse:
    return service.read(db, user.id)


@router.post("/refresh")
def refresh_weather(user: CurrentUser, db: Database,
                    service: WeatherService = Depends(get_weather_service)) -> WeatherResponse:
    return service.read(db, user.id, refresh=True)


@router.get("/cities")
def search_cities(user: CurrentUser, q: str = Query(min_length=1, max_length=40),
                  service: WeatherService = Depends(get_weather_service)) -> CitySearchResponse:
    return CitySearchResponse(cities=service.search_cities(q))


@router.put("/settings")
def save_settings(data: WeatherSettingsUpdate, user: CurrentUser, db: Database,
                  service: WeatherService = Depends(get_weather_service)) -> WeatherResponse:
    return service.save_settings(db, user.id, data)
