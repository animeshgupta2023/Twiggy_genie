from typing import Literal
from pydantic import BaseModel, Field, field_validator

DietType = Literal["veg", "jain", "eggetarian", "nonveg"]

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
    cleaned = value.strip().lower()
    # Map common plural/synonym forms to a canonical singular token
    synonyms = {
        "peanuts": "peanut",
        "groundnut": "peanut",
        "groundnuts": "peanut",
        "nuts": "tree_nut",
        "tree nuts": "tree_nut",
        "treenuts": "tree_nut",
        "tree nut": "tree_nut",
        "dairy": "dairy",
        "milk": "dairy",
        "lactose": "dairy",
        "eggs": "egg",
        "soybeans": "soy",
        "soya": "soy",
        "wheat": "gluten",
        "shellfish": "shellfish",
        "sesame seeds": "sesame",
    }
    if cleaned in synonyms:
        return synonyms[cleaned]
    if cleaned.endswith("s") and len(cleaned) > 3 and cleaned not in {"citrus"}:
        return cleaned[:-1]
    return cleaned


def default_coords_for_city(city: str) -> tuple[float, float]:
    return CITY_DEFAULT_COORDS.get(city.strip().lower(), (12.9716, 77.5946))


class SignupRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=6, max_length=128)
    city: str = "Bengaluru"
    address: str = "City Center"
    lat: float | None = None
    lng: float | None = None
    diet: DietType = "veg"
    allergens: list[str] = Field(default_factory=list)
    budget: int = Field(default=500, ge=50, le=50000)

    @field_validator("diet", mode="before")
    @classmethod
    def _norm_diet(cls, v: str) -> str:
        return normalize_diet(v)

    @field_validator("allergens", mode="before")
    @classmethod
    def _norm_allergens(cls, v: list[str]) -> list[str]:
        return sorted({normalize_allergen(a) for a in (v or []) if a and a.strip()})


class LoginRequest(BaseModel):
    email: str
    password: str


class ProfileUpdateRequest(BaseModel):
    city: str | None = None
    address: str | None = None
    lat: float | None = None
    lng: float | None = None
    diet: DietType | None = None
    allergens: list[str] | None = None
    budget: int | None = Field(default=None, ge=50, le=50000)

    @field_validator("diet", mode="before")
    @classmethod
    def _norm_diet(cls, v: str | None) -> str | None:
        return normalize_diet(v) if v is not None else None

    @field_validator("allergens", mode="before")
    @classmethod
    def _norm_allergens(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        return sorted({normalize_allergen(a) for a in v if a and a.strip()})


class EvalTokenRequest(BaseModel):
    diet: DietType = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    budget: int = Field(default=500, ge=50, le=50000)
    address: str | None = None
    lat: float | None = None
    lng: float | None = None

    @field_validator("diet", mode="before")
    @classmethod
    def _norm_diet(cls, v: str) -> str:
        return normalize_diet(v)

    @field_validator("allergens", mode="before")
    @classmethod
    def _norm_allergens(cls, v: list[str]) -> list[str]:
        return sorted({normalize_allergen(a) for a in (v or []) if a and a.strip()})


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