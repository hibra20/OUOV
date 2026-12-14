"""A long text that several places of one answer share is sent once.

Many rows of a plan or parts of a map can hold one and the same text. Written out for each
of them, a small file would become an answer of any size. ``frontend/src/api.ts`` puts the
texts back.
"""

from __future__ import annotations

from typing import Any

from fastapi.responses import JSONResponse

_LONG = 200  # shorter texts cost little where they stand


def shared(content: Any) -> Any:
    """``content`` as it is, or ``{"$texts": [...], "$data": ...}`` with ``{"$t": position}``
    wherever a long text stands that occurs more than once."""
    seen: set[str] = set()
    repeated: dict[str, int] = {}
    pending = [content]
    while pending:
        value = pending.pop()
        if isinstance(value, str):
            if len(value) > _LONG:
                if value in seen:
                    repeated.setdefault(value, len(repeated))
                else:
                    seen.add(value)
        elif isinstance(value, dict):
            pending.extend(value.values())
        elif isinstance(value, (list, tuple)):
            pending.extend(value)
    if not repeated:
        return content

    def replaced(value: Any) -> Any:
        if isinstance(value, str):
            position = repeated.get(value) if len(value) > _LONG else None
            return value if position is None else {"$t": position}
        if isinstance(value, dict):
            return {key: replaced(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [replaced(item) for item in value]
        return value

    return {"$texts": list(repeated), "$data": replaced(content)}


class SharedTextsResponse(JSONResponse):
    def render(self, content: Any) -> bytes:
        return super().render(shared(content))
