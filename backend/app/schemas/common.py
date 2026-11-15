from datetime import date
from typing import Annotated

from pydantic import BaseModel, BeforeValidator


class ErrorResponse(BaseModel):
    """可直接展示给客户端的错误说明。"""

    detail: str


def parse_work_date(value: object) -> date:
    """接受 YYYY-MM-DD 工作日期，不进行时区转换。"""
    if isinstance(value, str):
        try:
            parsed = date.fromisoformat(value)
        except ValueError:
            pass
        else:
            if parsed.isoformat() == value:
                return parsed
    raise ValueError("日期必须是有效的 YYYY-MM-DD")


WorkDate = Annotated[date, BeforeValidator(parse_work_date)]
