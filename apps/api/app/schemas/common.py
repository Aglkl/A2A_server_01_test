from datetime import UTC, datetime
from typing import Any
from uuid import uuid4


def now_utc() -> datetime:
    return datetime.now(UTC)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:16]}"


JsonDict = dict[str, Any]