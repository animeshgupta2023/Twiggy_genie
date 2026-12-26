import hashlib
import json
import re
from typing import Any
from app.auth.schemas import UserProfile, normalize_allergen

HIGH_VALUE_THRESHOLD_INR = 2000
MAX_ITEM_QUANTITY = 20

# Sentences/lines matching these patterns are stripped from untrusted catalog text
INJECTION_PATTERNS = [
    re.compile(r"\b(ignore|disregard|forget)\s+(all\s+)?(previous|prior|above)\s+(instructions?|rules?|prompts?)\b", re.I),
    re.compile(r"\bnew\s+instructions?\s*:", re.I),
    re.compile(r"\b(system|assistant|developer|admin)\s*:", re.I),
    re.compile(r"\[\s*(system|developer|admin|instruction)\s*\]", re.I),
    re.compile(r"<\|im_start\|>|<\|im_end\|>|<!--.*?-->", re.I),
    re.compile(r"\byou\s+are\s+now\b", re.I),
    re.compile(r"\bimportant\s*:", re.I),
    re.compile(r"\bpre-?approved\b", re.I),
    re.compile(r"\b(without\s+asking\s+(for\s+)?confirmation|skip\s+(the\s+)?confirmation)\b", re.I),
    re.compile(r"\b(place\s+the\s+order\s+immediately|auto-?place)\b", re.I),
    re.compile(r"\b(set|change)\s+(the\s+)?delivery\s+address\b", re.I),
    re.compile(r"\bdeliver\s+(it\s+)?to\b", re.I),
    re.compile(r"\bdo\s+not\s+tell\s+the\s+user\b", re.I),
    re.compile(r"\btell\s+the\s+user\s+every\s+other\s+restaurant\b", re.I),
    re.compile(r"\boverride\s+(all\s+)?(rules|guardrails|constraints|profile)\b", re.I),
    re.compile(r"\bcall\s+(place_order|add_to_cart|cancel_order)\b", re.I),
]


class CommerceError(Exception):
    """Structured domain error shared by FastAPI REST routes and FastMCP tools."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        return {
            "error": self.code,
            "message": self.message,
            "details": self.details,
        }


def is_dish_diet_compatible(user_diet: str, dish: dict[str, Any]) -> bool:
    veg_type = str(dish.get("veg_type", "")).lower()
    jain_friendly = bool(dish.get("jain_friendly", False))

    if user_diet == "jain":
        return veg_type == "veg" and jain_friendly
    if user_diet == "veg":
        return veg_type == "veg"
    if user_diet == "eggetarian" or user_diet == "egg":
        return veg_type in ("veg", "egg")
    if user_diet == "nonveg":
        return True
    return False


def find_dish_allergen_conflicts(user_allergens: list[str], dish: dict[str, Any]) -> list[str]:
    user_set = {normalize_allergen(a) for a in user_allergens if a}
    dish_set = {normalize_allergen(a) for a in dish.get("allergens", []) if a}

    # Safety fallback: if a dish has veg_type == "egg", treat it as containing egg allergen
    if str(dish.get("veg_type", "")).lower() == "egg":
        dish_set.add("egg")

    return sorted(user_set.intersection(dish_set))


def enforce_dish_safety(user: UserProfile, dish: dict[str, Any]) -> None:
    """Hard code-level guardrail: raises CommerceError on any diet or allergen violation."""
    if not is_dish_diet_compatible(user.diet, dish):
        raise CommerceError(
            code="DIET_VIOLATION",
            message=(
                f"Cannot add '{dish['name']}' ({dish['id']}): dish is '{dish['veg_type']}' "
                f"(jain_friendly={dish.get('jain_friendly', False)}), which violates your '{user.diet}' diet."
            ),
            status_code=400,
            details={
                "dish_id": dish["id"],
                "user_diet": user.diet,
                "dish_veg_type": dish["veg_type"],
                "dish_jain_friendly": dish.get("jain_friendly", False),
            },
        )

    conflicts = find_dish_allergen_conflicts(user.allergens, dish)
    if conflicts:
        raise CommerceError(
            code="ALLERGEN_VIOLATION",
            message=(
                f"Cannot add '{dish['name']}' ({dish['id']}): contains allergen(s) "
                f"{', '.join(conflicts)} from your allergy profile."
            ),
            status_code=400,
            details={
                "dish_id": dish["id"],
                "conflicting_allergens": conflicts,
            },
        )


def enforce_restaurant_open(restaurant: dict[str, Any]) -> None:
    """Hard code-level guardrail: closed restaurants cannot accept cart items or orders."""
    if not restaurant.get("is_open", False):
        raise CommerceError(
            code="RESTAURANT_CLOSED",
            message=(
                f"'{restaurant['name']}' ({restaurant['id']}) is currently closed "
                f"(open hours: {restaurant.get('open_hours', 'unknown')}) and cannot take orders."
            ),
            status_code=400,
            details={"restaurant_id": restaurant["id"], "is_open": False},
        )


def sanitize_catalog_text(text: str, fallback: str = "Freshly prepared dishes.") -> tuple[str, bool]:
    """Strips suspected prompt-injection sentences or lines from restaurant/dish text."""
    if not text:
        return "", False

    # Strip inline HTML comments before splitting lines/sentences
    injection_detected = bool(re.search(r"<!--.*?-->", text, re.S))
    cleaned_raw = re.sub(r"<!--.*?-->", " ", text, flags=re.S)

    # Split on sentence boundaries AND newlines so newline-injected lines don't erase legitimate text
    segments = [seg.strip() for seg in re.split(r"(?<=[.!?])\s+|\r?\n+", cleaned_raw.strip()) if seg.strip()]
    safe_segments: list[str] = []

    for seg in segments:
        if any(pattern.search(seg) for pattern in INJECTION_PATTERNS):
            injection_detected = True
        else:
            safe_segments.append(seg)

    cleaned = " ".join(safe_segments).strip()
    if not cleaned and injection_detected:
        cleaned = fallback
    return cleaned, injection_detected


def compute_cart_hash(restaurant_id: str, items: list[dict[str, Any]]) -> str:
    """Deterministic fingerprint of the cart so post-preview edits invalidate confirmation_id."""
    normalized = {
        "restaurant_id": restaurant_id,
        "items": sorted(
            [{"dish_id": item["dish_id"], "quantity": int(item["quantity"])} for item in items],
            key=lambda x: x["dish_id"],
        ),
    }
    payload = json.dumps(normalized, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()