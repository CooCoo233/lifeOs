from datetime import date
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints

from app.schemas.common import WorkDate as HabitDate


class HabitFields(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] | None = None


class HabitCreate(HabitFields):
    created_on: HabitDate = Field(alias="createdAt", description="用户本地的创建日期")


class HabitResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    note: str | None
    created_on: date = Field(serialization_alias="createdAt")


class HabitCheckinUpdate(BaseModel):
    completed: StrictBool


class HabitCheckinResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    habit_id: str = Field(serialization_alias="habitId")
    checkin_date: date = Field(serialization_alias="date")
    completed: bool = True
