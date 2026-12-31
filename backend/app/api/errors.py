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

from app.domain.masking import mask_accounts_in_text

logger = logging.getLogger("gotcha")


def log_path(request: Request) -> str:
    """The request path for a log line: no query string, and digit runs masked (NFR-003).

    A mistyped URL can carry an account number where an id belongs, so the path is
    masked like any other text before it is logged.
    """
    return mask_accounts_in_text(request.url.path)


def error_response(
    request: Request,
    status_code: int,
    detail: Any,
    headers: Optional[Dict[str, str]] = None,
    **extra: Any,
) -> JSONResponse:
    error_id = str(uuid.uuid4())
    level = logging.ERROR if status_code >= 500 else logging.INFO
    logger.log(level, "%s %s -> %d [error_id=%s]", request.method, log_path(request), status_code, error_id)
    content = {"detail": detail, "status_code": status_code, "error_id": error_id, **extra}
    return JSONResponse(status_code=status_code, content=content, headers=headers)
