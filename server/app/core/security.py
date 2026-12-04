"""Reviewer identity for refund decisions.

There is one fixed reviewer, configured in server/.env (REVIEWER_ID, REVIEWER_TOKEN). The
reviewer proves it is them with the token in the X-Reviewer-Token header; the identity that
gets recorded comes from the config, never from the request. Customers never have the token.
"""

import hmac

from fastapi import Header

from app.core.config import settings
from app.core.exceptions import ServiceUnavailableError, UnauthorizedError


def require_reviewer(x_reviewer_token: str | None = Header(default=None)) -> str:
    """FastAPI dependency: the authenticated reviewer's ID, or 401. Used for refund decisions and case ownership."""
    if not settings.reviewer_token:
        raise ServiceUnavailableError("Refund decisions are disabled: REVIEWER_TOKEN is not set.")
    if not x_reviewer_token or not hmac.compare_digest(
        x_reviewer_token.encode(), settings.reviewer_token.encode()
    ):
        raise UnauthorizedError("Only the reviewer can do this (decide refunds or take ownership of cases).")
    return settings.reviewer_id
