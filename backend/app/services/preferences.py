from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.models import UserPreference
from app.schemas.preferences import PreferencesResponse


def get_preferences(db: Session, user_id: int) -> PreferencesResponse:
    """返回已保存的偏好，无行时仅在响应中提供默认值。"""
    row = db.get(UserPreference, user_id)
    if row is None:
        return PreferencesResponse(week_start=1, updated_at=None)
    return PreferencesResponse.model_validate(row)


def update_preferences(db: Session, user_id: int, week_start: int) -> PreferencesResponse:
    """原子插入或更新偏好，提交成功后才返回保存结果。"""
    # 结束鉴权的读事务，在取得写锁后再生成保存时间。
    db.rollback()
    with db.begin():
        db.execute(text("BEGIN IMMEDIATE"))
        statement = insert(UserPreference).values(
            user_id=user_id, week_start=week_start, updated_at=datetime.now(UTC),
        )
        row = db.scalars(
            statement.on_conflict_do_update(
                index_elements=[UserPreference.user_id],
                set_={"week_start": statement.excluded.week_start, "updated_at": statement.excluded.updated_at},
            ).returning(UserPreference)
        ).one()
        result = PreferencesResponse.model_validate(row)
    return result
