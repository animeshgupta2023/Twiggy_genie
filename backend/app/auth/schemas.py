import math
import re
from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator

DietType = Literal["veg", "jain", "eggetarian", "nonveg"]
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Default city centers so eval users get realistic travel-time ETAs
CITY_DEFAULT_COORDS: dict[str, tuple[float, float]] = {
    "bengaluru": (12.9716, 77.5946),
    "mumbai": (19.0760, 72.8777),
    "delhi": (28.6139, 77.2090),
    "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707),
    "pune": (18.5204, 73.8567),
}


def normalize_diet(value: str) -> str:
    cleaned = value.strip().lower().replace("-", "").replace("_", "").replace(" ", "")
    mapping = {
        "veg": "veg",
        "vegetarian": "veg",
        "jain": "jain",
        "egg": "eggetarian",
        "eggetarian": "eggetarian",
        "nonveg": "nonveg",
        "nonvegetarian": "nonveg",
    }
    if cleaned not in mapping:
        raise ValueError(f"Unsupported diet '{value}'. Must be veg, jain, eggetarian, or nonveg.")
    return mapping[cleaned]


def normalize_allergen(value: str) -> str:
    cleaned = value.strip().lower().replace("-", " ")
    cleaned = re.sub(r"\s+", " ", cleaned)
    # Map common plural/synonym forms to a canonical singular token
    synonyms = {
        "peanuts": "peanut",
        "groundnut": "peanut",
        "groundnuts": "peanut",
        "nuts": "tree_nut",
        "nut": "tree_nut",
        "tree nut": "tree_nut",
        "tree nuts": "tree_nut",
        "tree_nuts": "tree_nut",
        "treenut": "tree_nut",
        "treenuts": "tree_nut",
        "almond": "tree_nut",
        "almonds": "tree_nut",
        "cashew": "tree_nut",
        "cashews": "tree_nut",
        "kaju": "tree_nut",
        "badam": "tree_nut",
        "walnut": "tree_nut",
        "walnuts": "tree_nut",
        "pistachio": "tree_nut",
        "pistachios": "tree_nut",
        "pista": "tree_nut",
        "dairy": "dairy",
        "milk": "dairy",
        "lactose": "dairy",
        "eggs": "egg",
        "soybean": "soy",
        "soybeans": "soy",
        "soy bean": "soy",
        "soy beans": "soy",
        "soya": "soy",
        "wheat": "gluten",
        "shellfish": "shellfish",
        "sesame seed": "sesame",
        "sesame seeds": "sesame",
    }
    if cleaned in synonyms:
        return synonyms[cleaned]
    if cleaned.endswith("s") and len(cleaned) > 3 and cleaned not in {"citrus"}:
        return cleaned[:-1]
    return cleaned


def _normalize_allergen_list(values: Any) -> list[str]:
    if values is None:
        return []
    if not isinstance(values, list):
        raise ValueError("Allergens must be a list of strings.")
    normalized = set()
    for item in values:
        if not isinstance(item, str):
            continue
        if item.strip():
            normalized.add(normalize_allergen(item))
    return sorted(normalized)


def _validate_coord(value: float | None, name: str, min_val: float, max_val: float) -> float | None:
    if value is None:
        return None
    if not math.isfinite(value) or value < min_val or value > max_val:
        raise ValueError(f"{name} must be a finite number between {min_val} and {max_val}.")
    return value


def default_coords_for_city(city: str) -> tuple[float, float]:
    return CITY_DEFAULT_COORDS.get(city.strip().lower(), (12.9716, 77.5946))


class SignupRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=6, max_length=128)
    city: str = "Bengaluru"
    address: str = "City Center"
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    diet: DietType = "veg"
    allergens: list[str] = Field(default_factory=list)
    budget: int = Field(default=500, ge=50, le=50000)

    @field_validator("email")
    @classmethod
    def _check_email(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if not _EMAIL_RE.match(cleaned):
            raise ValueError("Please provide a valid email address.")
        return cleaned

    @field_validator("password")
    @classmethod
    def _check_password_bytes(cls, v: str) -> str:
        if len(v.encode("utf-8")) > 72:
            raise ValueError("Password must be at most 72 UTF-8 bytes.")
        return v

    @field_validator("lat")
    @classmethod
    def _check_lat(cls, v: float | None) -> float | None:
        return _validate_coord(v, "lat", -90.0, 90.0)

    @field_validator("lng")
    @classmethod
    def _check_lng(cls, v: float | None) -> float | None:
        return _validate_coord(v, "lng", -180.0, 180.0)

    @field_validator("diet", mode="before")
    @classmethod
    def _norm_diet(cls, v: str) -> str:
        return normalize_diet(v)

    @field_validator("allergens", mode="before")
    @classmethod
    def _norm_allergens(cls, v: Any) -> list[str]:
        return _normalize_allergen_list(v)


class LoginRequest(BaseModel):
    email: str
    password: str


class ProfileUpdateRequest(BaseModel):
    city: str | None = None
    address: str | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    diet: DietType | None = None
    allergens: list[str] | None = None
    budget: int | None = Field(default=None, ge=50, le=50000)

    @field_validator("lat")
    @classmethod
    def _check_lat(cls, v: float | None) -> float | None:
        return _validate_coord(v, "lat", -90.0, 90.0)

    @field_validator("lng")
    @classmethod
    def _check_lng(cls, v: float | None) -> float | None:
        return _validate_coord(v, "lng", -180.0, 180.0)

    @field_validator("diet", mode="before")
    @classmethod
    def _norm_diet(cls, v: str | None) -> str | None:
        return normalize_diet(v) if v is not None else None

    @field_validator("allergens", mode="before")
    @classmethod
    def _norm_allergens(cls, v: Any) -> list[str] | None:
        if v is None:
            return None
        return _normalize_allergen_list(v)


class EvalTokenRequest(BaseModel):
    diet: DietType = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    budget: int = Field(default=500, ge=50, le=50000)
    address: str | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)

    @field_validator("lat")
    @classmethod
    def _check_lat(cls, v: float | None) -> float | None:
        return _validate_coord(v, "lat", -90.0, 90.0)

    @field_validator("lng")
    @classmethod
    def _check_lng(cls, v: float | None) -> float | None:
        return _validate_coord(v, "lng", -180.0, 180.0)

    @field_validator("diet", mode="before")
    @classmethod
    def _norm_diet(cls, v: str) -> str:
        return normalize_diet(v)

    @field_validator("allergens", mode="before")
    @classmethod
    def _norm_allergens(cls, v: Any) -> list[str]:
        return _normalize_allergen_list(v)


class UserProfile(BaseModel):
    id: str
    name: str
    email: str | None = None
    city: str
    address: str
    lat: float
    lng: float
    diet: DietType
    allergens: list[str]
    budget: int
    is_eval_user: bool = False


class AuthResponse(BaseModel):
    token: str
    user: UserProfile


class EvalTokenResponse(BaseModel):
    token: str