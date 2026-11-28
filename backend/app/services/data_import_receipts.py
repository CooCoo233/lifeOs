"""Read committed, owner-scoped import results independently of preview files."""

from collections.abc import Mapping
from json import loads
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session


def committed_import(db: Session, owner: int, operation_id: str) -> Mapping[str, Any] | None:
    return db.execute(text("""
        SELECT preview_id,file_sha256,result_json
        FROM data_import_batches
        WHERE user_id=:owner AND operation_id=:operation
    """), {"owner": owner, "operation": operation_id}).mappings().one_or_none()


def import_result(receipt: Mapping[str, Any]) -> dict[str, Any]:
    return loads(receipt["result_json"])
