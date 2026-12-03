from __future__ import annotations

import httpx
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import settings

bearer = HTTPBearer(auto_error=False)


async def get_current_user_id(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> str | None:
    """Validate API bearer tokens with Supabase Auth when hosted auth is enabled."""
    if not settings.supabase_url or not settings.supabase_publishable_key:
        return None
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail={"code": "auth_required", "message": "Sign in to access this dataset."})
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(5, connect=2)) as client:
            response = await client.get(
                settings.supabase_url.rstrip("/") + "/auth/v1/user",
                headers={
                    "apikey": settings.supabase_publishable_key,
                    "Authorization": f"Bearer {credentials.credentials}",
                },
            )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail={"code": "auth_unavailable", "message": "Sign-in validation is temporarily unavailable. Please retry."}) from exc
    if response.status_code in {401, 403}:
        raise HTTPException(status_code=401, detail={"code": "invalid_session", "message": "Your sign-in expired. Sign in again to continue."})
    if response.status_code != 200:
        raise HTTPException(status_code=503, detail={"code": "auth_unavailable", "message": "Sign-in validation is temporarily unavailable. Please retry."})
    try:
        user_id = response.json()["id"]
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=503, detail={"code": "auth_unavailable", "message": "Sign-in validation returned an invalid response."}) from exc
    return str(user_id)
