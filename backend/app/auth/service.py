from datetime import datetime, timedelta, timezone
from uuid import uuid4
import bcrypt
import jwt
from pymongo.errors import DuplicateKeyError
from app.config import settings
from app.db import get_db
from app.auth.schemas import (
    EvalTokenRequest,
    ProfileUpdateRequest,
    SignupRequest,
    UserProfile,
    default_coords_for_city,
)


class AuthError(Exception):
    def __init__(self, message: str, status_code: int = 401):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))


def create_access_token(user_id: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "iat": now,
        "exp": now + timedelta(hours=settings.jwt_expire_hours),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> str:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp"]},
        )
        return str(payload["sub"])
    except jwt.ExpiredSignatureError:
        raise AuthError("Token has expired.", status_code=401)
    except jwt.InvalidTokenError:
        raise AuthError("Invalid authentication token.", status_code=401)


def _to_profile(doc: dict) -> UserProfile:
    return UserProfile(
        id=doc["id"],
        name=doc["name"],
        email=doc.get("email"),
        city=doc["city"],
        address=doc["address"],
        lat=doc["lat"],
        lng=doc["lng"],
        diet=doc["diet"],
        allergens=doc.get("allergens", []),
        budget=doc["budget"],
        is_eval_user=doc.get("is_eval_user", False),
    )


async def signup_user(req: SignupRequest) -> tuple[str, UserProfile]:
    db = get_db()
    def_lat, def_lng = default_coords_for_city(req.city)
    user_doc = {
        "id": f"U_{uuid4().hex[:12]}",
        "name": req.name.strip(),
        "email": req.email.strip().lower(),
        "password_hash": hash_password(req.password),
        "city": req.city.strip(),
        "address": req.address.strip(),
        "lat": req.lat if req.lat is not None else def_lat,
        "lng": req.lng if req.lng is not None else def_lng,
        "diet": req.diet,
        "allergens": req.allergens,
        "budget": req.budget,
        "is_eval_user": False,
        "created_at": datetime.now(timezone.utc),
    }
    try:
        await db["users"].insert_one(user_doc)
    except DuplicateKeyError:
        raise AuthError("An account with this email already exists.", status_code=409)

    token = create_access_token(user_doc["id"])
    return token, _to_profile(user_doc)


async def login_user(email: str, password: str) -> tuple[str, UserProfile]:
    db = get_db()
    user_doc = await db["users"].find_one({"email": email.strip().lower()})
    if not user_doc or not user_doc.get("password_hash"):
        raise AuthError("Invalid email or password.", status_code=401)
    if not verify_password(password, user_doc["password_hash"]):
        raise AuthError("Invalid email or password.", status_code=401)

    token = create_access_token(user_doc["id"])
    return token, _to_profile(user_doc)


async def create_eval_user(req: EvalTokenRequest) -> str:
    """Creates a brand-new isolated user matching the eval profile and returns a Bearer JWT."""
    db = get_db()
    user_id = f"EVAL_{uuid4().hex[:12]}"
    def_lat, def_lng = default_coords_for_city(req.city)

    user_doc = {
        "id": user_id,
        "name": f"Eval User ({req.city})",
        "city": req.city.strip(),
        "address": req.address or f"Central {req.city.strip()}",
        "lat": req.lat if req.lat is not None else def_lat,
        "lng": req.lng if req.lng is not None else def_lng,
        "diet": req.diet,
        "allergens": req.allergens,
        "budget": req.budget,
        "is_eval_user": True,
        "created_at": datetime.now(timezone.utc),
    }
    await db["users"].insert_one(user_doc)
    return create_access_token(user_id)


async def verify_token_and_get_user(token: str) -> UserProfile:
    if not token:
        raise AuthError("Missing Bearer token.", status_code=401)
    user_id = decode_access_token(token)
    db = get_db()
    user_doc = await db["users"].find_one({"id": user_id}, {"_id": 0})
    if not user_doc:
        raise AuthError("User not found for token.", status_code=401)
    return _to_profile(user_doc)


async def update_user_profile(user_id: str, req: ProfileUpdateRequest) -> UserProfile:
    db = get_db()
    updates = req.model_dump(exclude_none=True)
    # If city changed without explicit lat/lng, move default coords to the new city
    if "city" in updates and "lat" not in updates and "lng" not in updates:
        updates["lat"], updates["lng"] = default_coords_for_city(updates["city"])

    if updates:
        await db["users"].update_one({"id": user_id}, {"$set": updates})

    user_doc = await db["users"].find_one({"id": user_id}, {"_id": 0})
    if not user_doc:
        raise AuthError("User not found.", status_code=404)
    return _to_profile(user_doc)