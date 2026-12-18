"""Tests for POST /api/v1/auth/refresh.

Calls the endpoint function directly with a decoded-token dict, so no app,
lifespan or database is involved.

History:
- 2026-12-18: added. A token with no ``permissions`` claim used to be
  refreshed into one carrying ``permissions: null`` (mypy arg-type error at
  auth.py's create_token call). Refresh now carries the claim forward and
  falls back to an empty list, which can only narrow access.
"""

import asyncio

import pytest
from fastapi import HTTPException

from funkygibbon.api.routers.auth import refresh_token, token_manager


def _refresh(user):
    resp = asyncio.run(refresh_token(user=user))
    return token_manager.verify_token(resp.access_token)


def test_refresh_preserves_permissions():
    perms = ["read", "write", "delete", "configure"]
    claims = _refresh({"sub": "admin", "role": "admin", "permissions": perms})
    assert claims["sub"] == "admin"
    assert claims["role"] == "admin"
    assert claims["permissions"] == perms


def test_refresh_without_permissions_claim_issues_empty_list_not_null():
    claims = _refresh({"sub": "admin", "role": "admin"})
    assert claims["permissions"] == []


def test_refresh_rejects_non_admin():
    with pytest.raises(HTTPException) as exc:
        asyncio.run(refresh_token(user={"sub": "g", "role": "guest", "permissions": ["read"]}))
    assert exc.value.status_code == 403
