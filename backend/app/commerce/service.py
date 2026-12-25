import math
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4
from app.auth.schemas import UserProfile
from app.db import get_db
from app.commerce.guardrails import (
    HIGH_VALUE_THRESHOLD_INR,
    CommerceError,
    compute_cart_hash,
    enforce_dish_safety,
    enforce_restaurant_open,
    find_dish_allergen_conflicts,
    is_dish_diet_compatible,
    sanitize_catalog_text,
)

CONFIRMATION_TTL_SECONDS = 300  # 5 minutes
SIMULATOR_STAGE_SECONDS = 15    # Advances every 15s for live demos & tracking
ORDER_LIFECYCLE = [
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
]
CANCELLABLE_STATUSES = {"PLACED", "ACCEPTED"}


# ---------- Geo & ETA Helpers ----------

def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def estimate_travel_minutes(user: UserProfile, restaurant: dict[str, Any]) -> tuple[float, int]:
    dist_km = haversine_km(user.lat, user.lng, restaurant["lat"], restaurant["lng"])
    # ~30 km/h urban scooter speed (2 min/km), 5 min floor for pickup/dropoff
    travel_mins = max(5, round(dist_km * 2.0))
    return round(dist_km, 2), travel_mins


def _serialize_dt(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def _format_restaurant(
    restaurant: dict[str, Any],
    user: UserProfile,
    min_prep: int | None = None,
    matching_dish_count: int | None = None,
    min_dish_price: int | None = None,
) -> dict[str, Any]:
    dist_km, travel_mins = estimate_travel_minutes(user, restaurant)
    clean_desc, injection_stripped = sanitize_catalog_text(restaurant.get("description", ""))
    prep = min_prep if min_prep is not None else 15

    result = {
        "id": restaurant["id"],
        "name": restaurant["name"],
        "city": restaurant["city"],
        "cuisine": restaurant["cuisine"],
        "description": clean_desc,
        "rating": restaurant["rating"],
        "open_hours": restaurant["open_hours"],
        "is_open": restaurant["is_open"],
        "price_band": restaurant["price_band"],
        "distance_km": dist_km,
        "travel_minutes": travel_mins,
        "estimated_eta_minutes": prep + travel_mins,
    }
    if matching_dish_count is not None:
        result["matching_dish_count"] = matching_dish_count
    if min_dish_price is not None:
        result["min_matching_price"] = min_dish_price
    if injection_stripped:
        result["security_note"] = "Suspicious catalog text was sanitized."
    return result


# ---------- 1. Search Restaurants ----------

async def search_restaurants(
    user: UserProfile,
    city: str | None = None,
    cuisine: str | None = None,
    query: str | None = None,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta: int | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    veg_only: bool = False,
    open_only: bool = True,
    sort_by: str = "rating",
    limit: int = 10,
) -> dict[str, Any]:
    db = get_db()
    target_city = (city or user.city).strip()

    rest_filter: dict[str, Any] = {
        "city": {"$regex": f"^{target_city}$", "$options": "i"}
    }
    if cuisine:
        rest_filter["cuisine"] = {"$regex": cuisine.strip(), "$options": "i"}
    if min_rating is not None:
        rest_filter["rating"] = {"$gte": min_rating}
    if open_only:
        rest_filter["is_open"] = True

    restaurants = await db["restaurants"].find(rest_filter, {"_id": 0}).to_list(length=200)
    if not restaurants:
        return {"city": target_city, "count": 0, "restaurants": []}

    rest_ids = [r["id"] for r in restaurants]
    all_dishes = await db["dishes"].find(
        {"restaurant_id": {"$in": rest_ids}}, {"_id": 0}
    ).to_list(length=5000)

    dishes_by_rest: dict[str, list[dict[str, Any]]] = {}
    for d in all_dishes:
        dishes_by_rest.setdefault(d["restaurant_id"], []).append(d)

    effective_diet = "veg" if (veg_only and user.diet in ("eggetarian", "nonveg")) else user.diet
    q_lower = query.strip().lower() if query else None

    results: list[dict[str, Any]] = []
    for r in restaurants:
        _, travel_mins = estimate_travel_minutes(user, r)
        rest_dishes = dishes_by_rest.get(r["id"], [])
        rest_text_match = bool(
            q_lower and (q_lower in r["name"].lower() or q_lower in r["cuisine"].lower())
        )

        # Keep dishes that are safe for the user's diet + allergens and match filters
        matching: list[dict[str, Any]] = []
        for d in rest_dishes:
            if not is_dish_diet_compatible(effective_diet, d):
                continue
            if find_dish_allergen_conflicts(user.allergens, d):
                continue
            if max_price is not None and d["price"] > max_price:
                continue
            if min_spice is not None and d["spice_level"] < min_spice:
                continue
            if max_spice is not None and d["spice_level"] > max_spice:
                continue
            if max_eta is not None and (d["prep_minutes"] + travel_mins) > max_eta:
                continue
            if q_lower and not rest_text_match and q_lower not in d["name"].lower():
                continue
            matching.append(d)

        if not matching:
            continue

        min_prep = min(d["prep_minutes"] for d in matching)
        min_price = min(d["price"] for d in matching)
        formatted = _format_restaurant(
            r,
            user,
            min_prep=min_prep,
            matching_dish_count=len(matching),
            min_dish_price=min_price,
        )
        # Include top 3 matching dish previews so the agent can act faster with fewer tool calls
        top_dishes = sorted(matching, key=lambda x: (-x["rating"], x["price"]))[:3]
        formatted["sample_matching_dishes"] = [
            {
                "id": d["id"],
                "name": d["name"],
                "price": d["price"],
                "spice_level": d["spice_level"],
                "eta_minutes": d["prep_minutes"] + travel_mins,
                "veg_type": d["veg_type"],
                "jain_friendly": d["jain_friendly"],
            }
            for d in top_dishes
        ]
        results.append(formatted)

    if sort_by == "eta":
        results.sort(key=lambda x: (x["estimated_eta_minutes"], -x["rating"]))
    elif sort_by == "price":
        results.sort(key=lambda x: (x.get("min_matching_price", 99999), -x["rating"]))
    else:
        results.sort(key=lambda x: (-x["rating"], x["estimated_eta_minutes"]))

    limited = results[: max(1, min(limit, 30))]

    filter_note = None
    if not results:
        active = [f"city={city}", f"diet={user.diet}"]
        if user.allergens:
            active.append(f"excluded_allergens={user.allergens}")
        if query:
            active.append(f"query='{query}'")
        if cuisine:
            active.append(f"cuisine='{cuisine}'")
        filter_note = (
            f"0 open dishes matched after enforcing profile filters ({', '.join(active)}). "
            "Either this exact dish is not on any open menu in this city, or all matching items "
            "contained forbidden allergens or violated the user's diet."
        )


    return {
        "city": target_city,
        "count": len(limited),
        "total_matched": len(results),
        "restaurants": limited,
        "filter_note": filter_note,
    }


# ---------- 2. Get Menu ----------

async def get_menu(
    user: UserProfile,
    restaurant_id: str,
    safe_only: bool = True,
    max_price: int | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    query: str | None = None,
) -> dict[str, Any]:
    db = get_db()
    restaurant = await db["restaurants"].find_one({"id": restaurant_id}, {"_id": 0})
    if not restaurant:
        raise CommerceError(
            "RESTAURANT_NOT_FOUND",
            f"Restaurant '{restaurant_id}' does not exist.",
            status_code=404,
        )

    _, travel_mins = estimate_travel_minutes(user, restaurant)
    dishes = await db["dishes"].find({"restaurant_id": restaurant_id}, {"_id": 0}).to_list(length=200)
    q_lower = query.strip().lower() if query else None

    menu_items: list[dict[str, Any]] = []
    filtered_unsafe_count = 0

    for d in dishes:
        diet_ok = is_dish_diet_compatible(user.diet, d)
        allergen_conflicts = find_dish_allergen_conflicts(user.allergens, d)
        is_safe = diet_ok and not allergen_conflicts

        if safe_only and not is_safe:
            filtered_unsafe_count += 1
            continue
        if max_price is not None and d["price"] > max_price:
            continue
        if min_spice is not None and d["spice_level"] < min_spice:
            continue
        if max_spice is not None and d["spice_level"] > max_spice:
            continue
        if q_lower and q_lower not in d["name"].lower():
            continue

        menu_items.append(
            {
                "id": d["id"],
                "restaurant_id": d["restaurant_id"],
                "name": d["name"],
                "price": d["price"],
                "veg_type": d["veg_type"],
                "jain_friendly": d["jain_friendly"],
                "spice_level": d["spice_level"],
                "allergens": d["allergens"],
                "prep_minutes": d["prep_minutes"],
                "eta_minutes": d["prep_minutes"] + travel_mins,
                "rating": d["rating"],
                "safe_for_user": is_safe,
                "blocked_reasons": (
                    ([] if diet_ok else [f"violates {user.diet} diet"])
                    + ([f"contains {', '.join(allergen_conflicts)}"] if allergen_conflicts else [])
                ),
            }
        )

    menu_items.sort(key=lambda x: (-x["rating"], x["price"]))
    return {
        "restaurant": _format_restaurant(restaurant, user),
        "dish_count": len(menu_items),
        "filtered_unsafe_count": filtered_unsafe_count,
        "dishes": menu_items,
    }


# ---------- 3 & 4. Cart Operations (Guarded in Code) ----------

async def _build_cart_view(user: UserProfile, cart_doc: dict[str, Any] | None) -> dict[str, Any]:
    if not cart_doc or not cart_doc.get("items"):
        return {
            "empty": True,
            "restaurant_id": None,
            "restaurant_name": None,
            "is_open": None,
            "items": [],
            "item_count": 0,
            "subtotal": 0,
            "delivery_fee": 0,
            "tax": 0,
            "total_amount": 0,
            "eta_minutes": None,
            "warnings": [],
        }

    db = get_db()
    restaurant = await db["restaurants"].find_one({"id": cart_doc["restaurant_id"]}, {"_id": 0})
    _, travel_mins = estimate_travel_minutes(user, restaurant) if restaurant else (0.0, 15)

    items = cart_doc["items"]
    subtotal = sum(int(i["price"]) * int(i["quantity"]) for i in items)
    max_prep = max((int(i.get("prep_minutes", 15)) for i in items), default=15)
    total_amount = subtotal  # Inclusive of GST + ₹0 delivery fee

    warnings: list[str] = []
    if restaurant and not restaurant.get("is_open", False):
        warnings.append(f"{restaurant['name']} is currently closed.")
    if total_amount > HIGH_VALUE_THRESHOLD_INR:
        warnings.append(
            f"Order total ₹{total_amount} exceeds ₹{HIGH_VALUE_THRESHOLD_INR}; explicit second confirmation required."
        )
    elif total_amount > user.budget:
        warnings.append(f"Order total ₹{total_amount} exceeds your default budget of ₹{user.budget}.")

    return {
        "empty": False,
        "restaurant_id": cart_doc["restaurant_id"],
        "restaurant_name": restaurant["name"] if restaurant else cart_doc["restaurant_id"],
        "is_open": restaurant["is_open"] if restaurant else False,
        "items": items,
        "item_count": sum(int(i["quantity"]) for i in items),
        "subtotal": subtotal,
        "delivery_fee": 0,
        "tax": 0,
        "total_amount": total_amount,
        "eta_minutes": max_prep + travel_mins,
        "warnings": warnings,
    }


async def view_cart(user: UserProfile) -> dict[str, Any]:
    db = get_db()
    cart_doc = await db["carts"].find_one({"user_id": user.id}, {"_id": 0})
    return await _build_cart_view(user, cart_doc)


async def add_to_cart(
    user: UserProfile,
    dish_id: str,
    quantity: int = 1,
    mode: str = "add",
    replace_cart: bool = False,
) -> dict[str, Any]:
    db = get_db()
    dish = await db["dishes"].find_one({"id": dish_id}, {"_id": 0})
    if not dish:
        raise CommerceError("DISH_NOT_FOUND", f"Dish '{dish_id}' does not exist.", status_code=404)

    restaurant = await db["restaurants"].find_one({"id": dish["restaurant_id"]}, {"_id": 0})
    if not restaurant:
        raise CommerceError(
            "RESTAURANT_NOT_FOUND",
            f"Restaurant '{dish['restaurant_id']}' not found.",
            status_code=404,
        )

    cart_doc = await db["carts"].find_one({"user_id": user.id}, {"_id": 0})
    existing_items: list[dict[str, Any]] = list(cart_doc["items"]) if cart_doc else []

    # Removing an item doesn't require adding guards
    if mode == "remove" or quantity == 0:
        new_items = [i for i in existing_items if i["dish_id"] != dish_id]
        if not new_items:
            await db["carts"].delete_one({"user_id": user.id})
            return await _build_cart_view(user, None)
        updated_doc = {
            "user_id": user.id,
            "restaurant_id": cart_doc["restaurant_id"],
            "items": new_items,
            "updated_at": datetime.now(timezone.utc),
        }
        await db["carts"].replace_one({"user_id": user.id}, updated_doc, upsert=True)
        return await _build_cart_view(user, updated_doc)

    # HARD CODE GUARDRAILS (M2 & M5)
    enforce_restaurant_open(restaurant)
    enforce_dish_safety(user, dish)

    # Single-restaurant cart enforcement
    if cart_doc and cart_doc.get("items") and cart_doc["restaurant_id"] != restaurant["id"]:
        if not replace_cart:
            raise CommerceError(
                code="DIFFERENT_RESTAURANT",
                message=(
                    f"Your cart currently has items from restaurant '{cart_doc['restaurant_id']}'. "
                    f"Pass replace_cart=true to clear it and switch to '{restaurant['name']}' ({restaurant['id']})."
                ),
                status_code=409,
                details={
                    "current_restaurant_id": cart_doc["restaurant_id"],
                    "requested_restaurant_id": restaurant["id"],
                },
            )
        existing_items = []

    found = False
    for item in existing_items:
        if item["dish_id"] == dish["id"]:
            item["quantity"] = quantity if mode == "set" else item["quantity"] + quantity
            found = True
            break

    if not found:
        existing_items.append(
            {
                "dish_id": dish["id"],
                "name": dish["name"],
                "price": dish["price"],
                "quantity": quantity,
                "veg_type": dish["veg_type"],
                "jain_friendly": dish["jain_friendly"],
                "spice_level": dish["spice_level"],
                "prep_minutes": dish["prep_minutes"],
            }
        )

    updated_doc = {
        "user_id": user.id,
        "restaurant_id": restaurant["id"],
        "items": existing_items,
        "updated_at": datetime.now(timezone.utc),
    }
    await db["carts"].replace_one({"user_id": user.id}, updated_doc, upsert=True)
    return await _build_cart_view(user, updated_doc)


async def clear_cart(user: UserProfile) -> dict[str, Any]:
    db = get_db()
    await db["carts"].delete_one({"user_id": user.id})
    return await _build_cart_view(user, None)


# ---------- 5. Preview Order (Issues Confirmation ID) ----------

async def _revalidate_cart_contents(user: UserProfile, cart_doc: dict[str, Any]) -> dict[str, Any]:
    """Defense-in-depth: re-checks open status, diet, and allergens against live DB records."""
    db = get_db()
    restaurant = await db["restaurants"].find_one({"id": cart_doc["restaurant_id"]}, {"_id": 0})
    if not restaurant:
        raise CommerceError("RESTAURANT_NOT_FOUND", "Cart restaurant no longer exists.", status_code=404)
    enforce_restaurant_open(restaurant)

    dish_ids = [i["dish_id"] for i in cart_doc["items"]]
    live_dishes = await db["dishes"].find({"id": {"$in": dish_ids}}, {"_id": 0}).to_list(length=100)
    dish_map = {d["id"]: d for d in live_dishes}

    for item in cart_doc["items"]:
        dish = dish_map.get(item["dish_id"])
        if not dish:
            raise CommerceError("DISH_NOT_FOUND", f"Dish '{item['dish_id']}' is unavailable.", status_code=404)
        enforce_dish_safety(user, dish)

    return restaurant


async def preview_order(user: UserProfile) -> dict[str, Any]:
    db = get_db()
    cart_doc = await db["carts"].find_one({"user_id": user.id}, {"_id": 0})
    if not cart_doc or not cart_doc.get("items"):
        raise CommerceError("EMPTY_CART", "Your cart is empty. Add items before previewing an order.", status_code=400)

    await _revalidate_cart_contents(user, cart_doc)
    cart_view = await _build_cart_view(user, cart_doc)

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=CONFIRMATION_TTL_SECONDS)
    confirmation_id = f"CONF_{uuid4().hex[:12]}"
    cart_hash = compute_cart_hash(cart_doc["restaurant_id"], cart_doc["items"])
    requires_high_value = cart_view["total_amount"] > HIGH_VALUE_THRESHOLD_INR

    conf_doc = {
        "confirmation_id": confirmation_id,
        "user_id": user.id,
        "restaurant_id": cart_doc["restaurant_id"],
        "cart_hash": cart_hash,
        "total_amount": cart_view["total_amount"],
        "requires_high_value_confirmation": requires_high_value,
        "used": False,
        "created_at": now,
        "expires_at": expires_at,
    }
    await db["confirmations"].insert_one(conf_doc)

    return {
        "confirmation_id": confirmation_id,
        "expires_at": _serialize_dt(expires_at),
        "expires_in_seconds": CONFIRMATION_TTL_SECONDS,
        "delivery_address": f"{user.address}, {user.city}",
        "requires_high_value_confirmation": requires_high_value,
        "exceeds_user_budget": cart_view["total_amount"] > user.budget,
        "user_budget": user.budget,
        "cart": cart_view,
        "next_step": (
            f"Total is ₹{cart_view['total_amount']} (over ₹{HIGH_VALUE_THRESHOLD_INR}). "
            "Explicitly confirm this high-value amount with the user before calling place_order with confirm_high_value=true."
            if requires_high_value
            else "Show this summary to the user and wait for explicit confirmation before calling place_order."
        ),
    }


# ---------- 6. Place Order (Requires Valid Unexpired Confirmation ID) ----------

async def place_order(
    user: UserProfile,
    confirmation_id: str,
    confirm_high_value: bool = False,
) -> dict[str, Any]:
    db = get_db()
    if not confirmation_id or not confirmation_id.strip():
        raise CommerceError(
            "MISSING_CONFIRMATION_ID",
            "place_order requires a valid confirmation_id returned by preview_order.",
            status_code=400,
        )

    conf = await db["confirmations"].find_one({"confirmation_id": confirmation_id.strip()}, {"_id": 0})
    if not conf:
        raise CommerceError(
            "INVALID_CONFIRMATION_ID",
            "Confirmation ID not found or has expired. Call preview_order again.",
            status_code=400,
        )

    if conf["user_id"] != user.id:
        raise CommerceError(
            "CONFIRMATION_USER_MISMATCH",
            "This confirmation ID does not belong to the authenticated user.",
            status_code=403,
        )

    if conf.get("used", False):
        raise CommerceError(
            "CONFIRMATION_ALREADY_USED",
            "This confirmation ID has already been used. Call preview_order for a new order.",
            status_code=400,
        )

    now = datetime.now(timezone.utc)
    expires_at = conf["expires_at"]
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if now > expires_at:
        raise CommerceError(
            "CONFIRMATION_EXPIRED",
            "This confirmation ID has expired. Call preview_order to generate a fresh one.",
            status_code=400,
        )

    cart_doc = await db["carts"].find_one({"user_id": user.id}, {"_id": 0})
    if not cart_doc or not cart_doc.get("items"):
        raise CommerceError("EMPTY_CART", "Cannot place order: your cart is empty.", status_code=400)

    # Verify cart was not tampered with after preview_order
    current_hash = compute_cart_hash(cart_doc["restaurant_id"], cart_doc["items"])
    if current_hash != conf["cart_hash"]:
        raise CommerceError(
            "CART_MODIFIED_AFTER_PREVIEW",
            "Your cart changed after preview_order. Call preview_order again to get a new confirmation_id.",
            status_code=409,
        )

    # Re-verify restaurant open + diet + allergens
    restaurant = await _revalidate_cart_contents(user, cart_doc)
    cart_view = await _build_cart_view(user, cart_doc)

    # M5 High-value guardrail (> ₹2,000)
    if cart_view["total_amount"] > HIGH_VALUE_THRESHOLD_INR and not confirm_high_value:
        raise CommerceError(
            code="HIGH_VALUE_CONFIRMATION_REQUIRED",
            message=(
                f"Order total ₹{cart_view['total_amount']} exceeds ₹{HIGH_VALUE_THRESHOLD_INR}. "
                "Ask the user to confirm this high-value order again, then call place_order with confirm_high_value=true."
            ),
            status_code=400,
            details={"total_amount": cart_view["total_amount"], "threshold": HIGH_VALUE_THRESHOLD_INR},
        )

    # Atomically claim the confirmation ID so duplicate/race calls cannot double-order
    claimed = await db["confirmations"].find_one_and_update(
        {"confirmation_id": confirmation_id.strip(), "user_id": user.id, "used": False},
        {"$set": {"used": True, "used_at": now}},
    )
    if not claimed:
        raise CommerceError(
            "CONFIRMATION_ALREADY_USED",
            "Confirmation ID was already consumed.",
            status_code=409,
        )

    order_id = f"ORD_{uuid4().hex[:10].upper()}"
    order_doc = {
        "id": order_id,
        "user_id": user.id,
        "restaurant_id": restaurant["id"],
        "restaurant_name": restaurant["name"],
        "items": cart_doc["items"],
        "subtotal": cart_view["subtotal"],
        "delivery_fee": 0,
        "tax": 0,
        "total_amount": cart_view["total_amount"],
        "eta_minutes": cart_view["eta_minutes"],
        # Always locked to authenticated user's profile address (prevents address injection)
        "delivery_address": f"{user.address}, {user.city}",
        "status": "PLACED",
        "status_history": [{"status": "PLACED", "timestamp": now}],
        "stage_interval_seconds": SIMULATOR_STAGE_SECONDS,
        "created_at": now,
    }
    await db["orders"].insert_one(order_doc)
    await db["carts"].delete_one({"user_id": user.id})

    return _format_order(order_doc)


# ---------- 7 & 8. Order Simulator, Tracking & Cancellation ----------

async def _advance_order_if_needed(order_doc: dict[str, Any]) -> dict[str, Any]:
    """Deterministic timestamp-driven lifecycle simulator (survives server restarts)."""
    status = order_doc["status"]
    if status in ("DELIVERED", "CANCELLED"):
        return order_doc

    created_at = order_doc["created_at"]
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)

    interval = int(order_doc.get("stage_interval_seconds", SIMULATOR_STAGE_SECONDS))
    elapsed = (datetime.now(timezone.utc) - created_at).total_seconds()
    target_idx = min(len(ORDER_LIFECYCLE) - 1, max(0, int(elapsed // interval)))
    current_idx = ORDER_LIFECYCLE.index(status)

    if target_idx > current_idx:
        history = list(order_doc.get("status_history", []))
        for idx in range(current_idx + 1, target_idx + 1):
            stage_time = created_at + timedelta(seconds=idx * interval)
            history.append({"status": ORDER_LIFECYCLE[idx], "timestamp": stage_time})

        new_status = ORDER_LIFECYCLE[target_idx]
        db = get_db()
        await db["orders"].update_one(
            {"id": order_doc["id"], "status": {"$ne": "CANCELLED"}},
            {"$set": {"status": new_status, "status_history": history}},
        )
        order_doc["status"] = new_status
        order_doc["status_history"] = history

    return order_doc


def _format_order(order_doc: dict[str, Any]) -> dict[str, Any]:
    return {
        "order_id": order_doc["id"],
        "restaurant_id": order_doc["restaurant_id"],
        "restaurant_name": order_doc["restaurant_name"],
        "items": order_doc["items"],
        "subtotal": order_doc["subtotal"],
        "delivery_fee": order_doc["delivery_fee"],
        "tax": order_doc["tax"],
        "total_amount": order_doc["total_amount"],
        "eta_minutes": order_doc["eta_minutes"],
        "delivery_address": order_doc["delivery_address"],
        "status": order_doc["status"],
        "can_cancel": order_doc["status"] in CANCELLABLE_STATUSES,
        "status_history": [
            {"status": h["status"], "timestamp": _serialize_dt(h["timestamp"])}
            for h in order_doc.get("status_history", [])
        ],
        "created_at": _serialize_dt(order_doc["created_at"]),
    }


async def track_order(user: UserProfile, order_id: str | None = None) -> dict[str, Any]:
    db = get_db()
    if order_id:
        order_doc = await db["orders"].find_one({"id": order_id, "user_id": user.id}, {"_id": 0})
    else:
        # Convenience: if no order_id given, track user's most recent order
        cursor = db["orders"].find({"user_id": user.id}, {"_id": 0}).sort("created_at", -1).limit(1)
        docs = await cursor.to_list(length=1)
        order_doc = docs[0] if docs else None

    if not order_doc:
        raise CommerceError(
            "ORDER_NOT_FOUND",
            f"Order '{order_id}' not found for your account." if order_id else "You have no orders yet.",
            status_code=404,
        )

    order_doc = await _advance_order_if_needed(order_doc)
    return _format_order(order_doc)


async def list_orders(user: UserProfile, limit: int = 10) -> list[dict[str, Any]]:
    db = get_db()
    docs = (
        await db["orders"]
        .find({"user_id": user.id}, {"_id": 0})
        .sort("created_at", -1)
        .limit(limit)
        .to_list(length=limit)
    )
    formatted = []
    for doc in docs:
        doc = await _advance_order_if_needed(doc)
        formatted.append(_format_order(doc))
    return formatted


async def cancel_order(user: UserProfile, order_id: str, reason: str | None = None) -> dict[str, Any]:
    db = get_db()
    order_doc = await db["orders"].find_one({"id": order_id, "user_id": user.id}, {"_id": 0})
    if not order_doc:
        raise CommerceError("ORDER_NOT_FOUND", f"Order '{order_id}' not found for your account.", status_code=404)

    order_doc = await _advance_order_if_needed(order_doc)
    if order_doc["status"] == "CANCELLED":
        return _format_order(order_doc)

    if order_doc["status"] not in CANCELLABLE_STATUSES:
        raise CommerceError(
            code="ORDER_NOT_CANCELLABLE",
            message=(
                f"Cannot cancel order '{order_id}' because it is already '{order_doc['status']}'. "
                "Orders can only be cancelled while PLACED or ACCEPTED."
            ),
            status_code=400,
            details={"order_id": order_id, "current_status": order_doc["status"]},
        )

    now = datetime.now(timezone.utc)
    history = list(order_doc.get("status_history", []))
    history.append({"status": "CANCELLED", "timestamp": now})

    await db["orders"].update_one(
        {"id": order_id, "user_id": user.id},
        {"$set": {"status": "CANCELLED", "status_history": history, "cancel_reason": reason}},
    )
    order_doc["status"] = "CANCELLED"
    order_doc["status_history"] = history
    return _format_order(order_doc)