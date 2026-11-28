"""Commit request for a previously diagnosed portable package."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints, UUID4


class ImportCommit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operation_id: UUID4
    file_sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    mode: Literal["empty_account"]
