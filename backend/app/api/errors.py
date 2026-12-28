"""The one error envelope (docs/api_contract.md, NFR-017).

Every error response is `{"detail", "status_code", "error_id"}`, plus optional
extra keys (for example `errors` for a rejected CSV). The error_id is written to
the log with the method, path and status, so support can match the two.
Details are fixed, safe messages: never submitted values or row data (NFR-004).
"""

from __future__ import annotations

import logging
import uuid
from typing import Any, Dict, Optional

from fastapi import Request
from fastapi.responses import JSONResponse

logger = logging.getLogger("gotcha")


def error_response(
    request: Request,
    status_code: int,
    detail: Any,
    headers: Optional[Dict[str, str]] = None,
    **extra: Any,
) -> JSONResponse:
    error_id = str(uuid.uuid4())
    level = logging.ERROR if status_code >= 500 else logging.INFO
    logger.log(level, "%s %s -> %d [error_id=%s]", request.method, request.url.path, status_code, error_id)
    content = {"detail": detail, "status_code": status_code, "error_id": error_id, **extra}
    return JSONResponse(status_code=status_code, content=content, headers=headers)
