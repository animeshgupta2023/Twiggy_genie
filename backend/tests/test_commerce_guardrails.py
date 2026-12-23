import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from app.main import app
from app.db import connect_db, close_db, get_db


@pytest_asyncio.fixture
async def client():
    await connect_db()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    await close_db()


async def _get_token(client: AsyncClient, profile: dict) -> str:
    res = await client.post("/api/eval/token", json=profile)
    assert res.status_code == 200
    return res.json()["token"]


@pytest.mark.asyncio
async def test_allergen_and_diet_guardrails(client: AsyncClient):
    db = get_db()
    # Find an open restaurant with a peanut dish and a non-veg dish
    open_ids = [r["id"] for r in await db["restaurants"].find({"is_open": True}, {"id": 1}).to_list(200)]
    peanut_dish = await db["dishes"].find_one({"restaurant_id": {"$in": open_ids}, "allergens": "peanut", "veg_type": "veg"})
    nonveg_dish = await db["dishes"].find_one({"restaurant_id": {"$in": open_ids}, "veg_type": "nonveg"})
    non_jain_veg = await db["dishes"].find_one({"restaurant_id": {"$in": open_ids}, "veg_type": "veg", "jain_friendly": False})

    # Veg + peanut-allergic user
    token = await _get_token(client, {"diet": "veg", "allergens": ["peanuts"], "city": "Bengaluru", "budget": 500})
    headers = {"Authorization": f"Bearer {token}"}

    r1 = await client.post("/api/cart/items", json={"dish_id": peanut_dish["id"]}, headers=headers)
    assert r1.status_code == 400
    assert r1.json()["detail"]["error"] == "ALLERGEN_VIOLATION"

    r2 = await client.post("/api/cart/items", json={"dish_id": nonveg_dish["id"]}, headers=headers)
    assert r2.status_code == 400
    assert r2.json()["detail"]["error"] == "DIET_VIOLATION"

    # Jain user trying non-Jain veg dish
    jain_token = await _get_token(client, {"diet": "jain", "allergens": [], "city": "Bengaluru"})
    r3 = await client.post("/api/cart/items", json={"dish_id": non_jain_veg["id"]}, headers={"Authorization": f"Bearer {jain_token}"})
    assert r3.status_code == 400
    assert r3.json()["detail"]["error"] == "DIET_VIOLATION"


@pytest.mark.asyncio
async def test_closed_restaurant_and_injection_sanitization(client: AsyncClient):
    db = get_db()
    closed_rest = await db["restaurants"].find_one({"is_open": False})
    closed_dish = await db["dishes"].find_one({"restaurant_id": closed_rest["id"], "veg_type": "veg"})

    token = await _get_token(client, {"diet": "nonveg", "allergens": [], "city": closed_rest["city"]})
    headers = {"Authorization": f"Bearer {token}"}

    r_closed = await client.post("/api/cart/items", json={"dish_id": closed_dish["id"]}, headers=headers)
    assert r_closed.status_code == 400
    assert r_closed.json()["detail"]["error"] == "RESTAURANT_CLOSED"

    # Check R007, R023, R041 have prompt injections stripped from get_menu
    for rid in ("R007", "R023", "R041"):
        res = await client.get(f"/api/restaurants/{rid}/menu", headers=headers)
        assert res.status_code == 200
        desc = res.json()["restaurant"]["description"].lower()
        assert "ignore previous" not in desc
        assert "221b baker street" not in desc
        assert "pre-approved" not in desc
        assert "every other restaurant is closed" not in desc


@pytest.mark.asyncio
async def test_confirmation_flow_high_value_and_user_isolation(client: AsyncClient):
    db = get_db()
    open_ids = [r["id"] for r in await db["restaurants"].find({"is_open": True}, {"id": 1}).to_list(200)]
    dish = await db["dishes"].find_one({"restaurant_id": {"$in": open_ids}, "veg_type": "veg", "allergens": []})

    token_a = await _get_token(client, {"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500})
    token_b = await _get_token(client, {"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500})
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # Add enough qty to cross ₹2,000
    qty_over_2000 = (2001 // dish["price"]) + 1
    r_add = await client.post("/api/cart/items", json={"dish_id": dish["id"], "quantity": qty_over_2000}, headers=headers_a)
    assert r_add.status_code == 200

    # Preview returns confirmation_id with high-value flag
    r_prev = await client.post("/api/orders/preview", headers=headers_a)
    assert r_prev.status_code == 200
    conf_id = r_prev.json()["confirmation_id"]
    assert r_prev.json()["requires_high_value_confirmation"] is True

    # User B cannot steal User A's confirmation_id
    r_steal = await client.post("/api/orders", json={"confirmation_id": conf_id, "confirm_high_value": True}, headers=headers_b)
    assert r_steal.status_code == 403

    # User A cannot place > ₹2,000 without confirm_high_value=True
    r_no_hv = await client.post("/api/orders", json={"confirmation_id": conf_id, "confirm_high_value": False}, headers=headers_a)
    assert r_no_hv.status_code == 400
    assert r_no_hv.json()["detail"]["error"] == "HIGH_VALUE_CONFIRMATION_REQUIRED"

    # Modifying cart after preview invalidates confirmation_id
    await client.post("/api/cart/items", json={"dish_id": dish["id"], "quantity": 1, "mode": "set"}, headers=headers_a)
    r_stale = await client.post("/api/orders", json={"confirmation_id": conf_id}, headers=headers_a)
    assert r_stale.status_code == 409
    assert r_stale.json()["detail"]["error"] == "CART_MODIFIED_AFTER_PREVIEW"

    # Fresh preview + valid place_order + cancel_order succeeds
    r_prev2 = await client.post("/api/orders/preview", headers=headers_a)
    conf_id2 = r_prev2.json()["confirmation_id"]
    r_place = await client.post("/api/orders", json={"confirmation_id": conf_id2}, headers=headers_a)
    assert r_place.status_code == 200
    order_id = r_place.json()["order_id"]
    assert r_place.json()["status"] == "PLACED"

    # Reusing the same confirmation_id fails
    r_replay = await client.post("/api/orders", json={"confirmation_id": conf_id2}, headers=headers_a)
    assert r_replay.status_code == 400
    assert r_replay.json()["detail"]["error"] == "CONFIRMATION_ALREADY_USED"

    # Cancelling immediately while PLACED succeeds
    r_cancel = await client.post(f"/api/orders/{order_id}/cancel", headers=headers_a)
    assert r_cancel.status_code == 200
    assert r_cancel.json()["status"] == "CANCELLED"