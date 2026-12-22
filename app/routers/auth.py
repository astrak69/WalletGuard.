from fastapi import APIRouter, Depends, Request

from app.config import get_settings
from app.schemas import LoginIn
from app.security.auth import authenticate, create_access_token, get_current_user
from app.serialization import to_json

router = APIRouter(prefix="/api/auth", tags=["Authentification"])


@router.post("/login", summary="Connexion (retourne un jeton JWT)")
def login(body: LoginIn, request: Request):
    user = authenticate(body.email, body.password, request, body.device_id)
    return {"access_token": create_access_token(user), "token_type": "bearer",
            "expires_in": get_settings().jwt_expire_minutes * 60,
            "user": {"user_code": user["user_code"], "full_name": user["full_name"], "role": user["role"]}}


@router.get("/me", summary="Profil de l'utilisateur connecté")
def me(user: dict = Depends(get_current_user)):
    return to_json({k: user.get(k) for k in ("user_code", "full_name", "email", "role", "status",
                                             "kyc_level", "address", "devices", "last_login_at")})
