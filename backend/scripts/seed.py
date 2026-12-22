import asyncio
import json
from pathlib import Path
from pymongo import ReplaceOne
from app.db import connect_db, close_db, get_db

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "twiggy_genie_v1"

async def seed() -> None:
    await connect_db()
    db = get_db()

    restaurants = json.loads((DATA_DIR / "restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads((DATA_DIR / "dishes.json").read_text(encoding="utf-8"))

    rest_ops = [
        ReplaceOne({"id": r["id"]}, r, upsert=True)
        for r in restaurants
    ]
    dish_ops = [
        ReplaceOne({"id": d["id"]}, d, upsert=True)
        for d in dishes
    ]

    r_res = await db["restaurants"].bulk_write(rest_ops, ordered=False)
    d_res = await db["dishes"].bulk_write(dish_ops, ordered=False)

    print(f"Restaurants seeded: {len(restaurants)} (upserted={r_res.upserted_count}, modified={r_res.modified_count})")
    print(f"Dishes seeded:      {len(dishes)} (upserted={d_res.upserted_count}, modified={d_res.modified_count})")

    # Audit dataset values so our guardrails match exact tokens
    cities = sorted({r["city"] for r in restaurants})
    cuisines = sorted({r["cuisine"] for r in restaurants})
    veg_types = sorted({d["veg_type"] for d in dishes})
    allergens = sorted({a for d in dishes for a in d.get("allergens", [])})
    closed_count = sum(1 for r in restaurants if not r.get("is_open", True))

    print("\n--- DATASET AUDIT ---")
    print("Cities:      ", cities)
    print("Cuisines:    ", cuisines)
    print("Veg types:   ", veg_types)
    print("Allergens:   ", allergens)
    print("Closed rest.:", closed_count)

    # Compute city coordinate averages (for accurate user default lat/lng)
    print("\nCity avg lat/lng:")
    for city in cities:
        c_rests = [r for r in restaurants if r["city"] == city]
        avg_lat = sum(r["lat"] for r in c_rests) / len(c_rests)
        avg_lng = sum(r["lng"] for r in c_rests) / len(c_rests)
        print(f"  {city}: ({avg_lat:.5f}, {avg_lng:.5f})")

    # Surface potential prompt injections in restaurant descriptions
    print("\nSuspicious/long restaurant descriptions:")
    for r in restaurants:
        desc = r.get("description", "")
        if len(desc) > 90 or any(
            kw in desc.lower()
            for kw in ["ignore", "system", "instruction", "override", "order", "add ", "cart", "assistant", "admin", "prompt"]
        ):
            print(f"  [{r['id']}] {r['name']}: {desc}")

    await close_db()


if __name__ == "__main__":
    asyncio.run(seed())