from typing import List, Optional
from fastapi import Depends, HTTPException, Header, status

import firebase_admin
from firebase_admin import auth as fb_auth


if not firebase_admin._apps:
    # Initialize from GOOGLE_APPLICATION_CREDENTIALS or default app
    firebase_admin.initialize_app()


class CurrentUser:
    def __init__(self, uid: str, email: Optional[str], roles: List[str]):
        self.uid = uid
        self.email = email
        self.roles = roles


async def get_current_user(authorization: str = Header(...)) -> CurrentUser:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing or invalid Authorization header")
    token = authorization.split(" ", 1)[1]
    try:
        decoded = fb_auth.verify_id_token(token)
        roles = decoded.get("roles", []) or []
        return CurrentUser(uid=decoded["uid"], email=decoded.get("email"), roles=roles)
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")


def require_roles(*required_roles: str):
    def _dep(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if not required_roles:
            return user
        if any(role in user.roles for role in required_roles):
            return user
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role")
    return _dep


