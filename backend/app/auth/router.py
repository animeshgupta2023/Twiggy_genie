from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from app.auth.schemas import (
    AuthResponse,
    EvalTokenRequest,
    EvalTokenResponse,
    LoginRequest,
    ProfileUpdateRequest,
    SignupRequest,
    UserProfile,
)
from app.auth import service

router = APIRouter(prefix="/api", tags=["Auth & Profile"])
bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> UserProfile:
    if creds is None or creds.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Missing Bearer token.")
    try:
        return await service.verify_token_and_get_user(creds.credentials)
    except service.AuthError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message)


@router.post("/auth/signup", response_model=AuthResponse, status_code=201)
async def signup(req: SignupRequest):
    try:
        token, user = await service.signup_user(req)
        return AuthResponse(token=token, user=user)
    except service.AuthError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message)


@router.post("/auth/login", response_model=AuthResponse)
async def login(req: LoginRequest):
    try:
        token, user = await service.login_user(req.email, req.password)
        return AuthResponse(token=token, user=user)
    except service.AuthError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message)


@router.get("/auth/me", response_model=UserProfile)
async def get_me(user: UserProfile = Depends(get_current_user)):
    return user


@router.patch("/auth/profile", response_model=UserProfile)
async def patch_profile(
    req: ProfileUpdateRequest,
    user: UserProfile = Depends(get_current_user),
):
    try:
        return await service.update_user_profile(user.id, req)
    except service.AuthError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message)


@router.post("/eval/token", response_model=EvalTokenResponse)
async def create_eval_token(req: EvalTokenRequest):
    """Required hackathon contract: creates a fresh user with the given profile and returns a Bearer JWT."""
    token = await service.create_eval_user(req)
    return EvalTokenResponse(token=token)