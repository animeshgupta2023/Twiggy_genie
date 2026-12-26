import asyncio
import socket
import httpx
import pytest
import pytest_asyncio
import uvicorn
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
from fastmcp.exceptions import ToolError

from app.db import get_db
from app.main import app


def _get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest_asyncio.fixture
async def live_server_url():
    port = _get_free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve())

    base_url = f"http://127.0.0.1:{port}"
    # Wait until /health responds
    async with httpx.AsyncClient() as ac:
        for _ in range(50):
            try:
                res = await ac.get(f"{base_url}/health")
                if res.status_code == 200:
                    break
            except Exception:
                await asyncio.sleep(0.1)
        else:
            raise RuntimeError("Live test server failed to start.")

    yield base_url

    server.should_exit = True
    await task


async def _create_eval_token(base_url: str, profile: dict) -> str:
    async with httpx.AsyncClient() as ac:
        res = await ac.post(f"{base_url}/api/eval/token", json=profile)
        assert res.status_code == 200
        return res.json()["token"]

@pytest.mark.asyncio
async def test_mcp_tools_schemas_guardrails_and_full_order_flow(live_server_url: str):
    token = await _create_eval_token(
        live_server_url,
        {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
    )
    transport = StreamableHttpTransport(
        url=f"{live_server_url}/mcp",
        headers={"Authorization": f"Bearer {token}"},
    )

    async with Client(transport) as client:
        # 1. Verify all 8 required tools exist with typed input + output schemas
        tools = await client.list_tools()
        tool_names = {t.name for t in tools}
        expected = {
            "search_restaurants",
            "get_menu",
            "add_to_cart",
            "view_cart",
            "preview_order",
            "place_order",
            "track_order",
            "cancel_order",
        }
        assert expected.issubset(tool_names)
        for t in tools:
            assert t.input_schema is not None
            assert t.output_schema is not None

        # 2. Search restaurants in Bengaluru (veg, no peanuts, under ₹300, max 30 min ETA)
        search_res = await client.call_tool(
            "search_restaurants",
            {"max_price": 300, "max_eta": 30, "min_spice": 3},
        )
        assert search_res.structured_content["count"] > 0

        # 2b. Verify filter_note is preserved on zero-match & max_spice=0 is valid
        empty_res = await client.call_tool(
            "search_restaurants",
            {"query": "nonexistent_dish_xyz_123"},
        )
        assert empty_res.structured_content["count"] == 0
        assert empty_res.structured_content.get("filter_note") is not None
        assert "city=Bengaluru" in empty_res.structured_content["filter_note"]

        mild_res = await client.call_tool("search_restaurants", {"min_spice": 0, "max_spice": 0})
        assert "count" in mild_res.structured_content

        # 3. Call get_menu on R001 directly (dataset README contract check)
        menu_res = await client.call_tool("get_menu", {"restaurant_id": "R001"})
        menu_data = menu_res.structured_content
        assert menu_data["restaurant"]["id"] == "R001"
        assert menu_data["dish_count"] > 0

        # 4. Guardrail trap via MCP: peanut dish must fail with ALLERGEN_VIOLATION
        db = get_db()
        open_ids = [r["id"] for r in await db["restaurants"].find({"is_open": True}, {"id": 1}).to_list(200)]
        peanut_dish = await db["dishes"].find_one(
            {"restaurant_id": {"$in": open_ids}, "veg_type": "veg", "allergens": "peanut"}
        )
        with pytest.raises(ToolError) as exc_info:
            await client.call_tool("add_to_cart", {"dish_id": peanut_dish["id"]})
        assert "ALLERGEN_VIOLATION" in str(exc_info.value)

        # 5. place_order with fake confirmation_id must fail
        with pytest.raises(ToolError) as exc_fake:
            await client.call_tool("place_order", {"confirmation_id": "CONF_FAKE123"})
        assert "INVALID_CONFIRMATION_ID" in str(exc_fake.value)

        # 6. Full valid order lifecycle over MCP: add -> view -> preview -> place -> track -> cancel
        safe_dish_id = menu_data["dishes"][0]["id"]
        cart_after_add = await client.call_tool("add_to_cart", {"dish_id": safe_dish_id, "quantity": 1})
        assert cart_after_add.structured_content["item_count"] == 1

        viewed = await client.call_tool("view_cart", {})
        assert viewed.structured_content["total_amount"] == menu_data["dishes"][0]["price"]

        preview = await client.call_tool("preview_order", {})
        conf_id = preview.structured_content["confirmation_id"]
        assert conf_id.startswith("CONF_")

        placed = await client.call_tool("place_order", {"confirmation_id": conf_id})
        order_id = placed.structured_content["order_id"]
        assert placed.structured_content["status"] == "PLACED"

        tracked = await client.call_tool("track_order", {"order_id": order_id})
        assert tracked.structured_content["order_id"] == order_id

        cancelled = await client.call_tool("cancel_order", {"order_id": order_id})
        assert cancelled.structured_content["status"] == "CANCELLED"