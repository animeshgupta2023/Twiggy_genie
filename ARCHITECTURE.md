# Twiggy Genie — Architecture

Twiggy Genie is a single-monorepo food-ordering platform designed so both **Twiggy's own web agent (Genie)** and **any external MCP client** (Claude, ChatGPT, MCP Inspector) interact with the exact same authenticated **FastMCP** Streamable HTTP endpoint and shared **Commerce Service Layer**.

## 1. System Diagram

```mermaid
flowchart LR
    UI["React 19 Web App<br/>(Chat + Tool Trace + Live Cart + Order Tracker)"]
    EXT["External MCP Clients<br/>(Claude / ChatGPT / MCP Inspector)"]

    subgraph API["FastAPI Backend (backend/app/main.py)"]
        AUTH["Auth Router & Service<br/>/api/auth/* · /api/eval/token<br/>JWT (HS256) + Async bcrypt"]
        REST["Commerce Router<br/>/api/restaurants · /api/cart · /api/orders"]
        AGENT["Genie Agent Router<br/>/api/chat · /api/chat/stream (SSE)<br/>/api/orders/{id}/stream (SSE)"]
        MCP["FastMCP Server (/mcp)<br/>Stateless Streamable HTTP<br/>8 Typed Tools + Bearer Auth Middleware"]
        GRAPH["LangGraph ReAct Agent<br/>Gemini + Bounded MemorySaver<br/>Same-Turn Preview Gate"]
        SVC["Shared Commerce Service Layer<br/>& Code-Level Guardrails<br/>(Diet · Allergens · Open · Qty · Confirmation · Sanitizer)"]
    end

    DB[("MongoDB<br/>users · restaurants · dishes<br/>carts · confirmations · orders")]

    UI -- "REST + SSE (Bearer JWT)" --> AUTH
    UI -- "REST (Bearer JWT)" --> REST
    UI -- "SSE (Bearer JWT)" --> AGENT
    AGENT --> GRAPH
    GRAPH -- "Streamable HTTP + Bearer JWT" --> MCP
    EXT -- "Streamable HTTP + Bearer JWT" --> MCP
    REST --> SVC
    MCP --> SVC
    AUTH --> DB
    SVC --> DB
```

**Core design principle:** Both `/api/*` and `/mcp` call `app/commerce/service.py` directly. Genie does not bypass `/mcp`—it discovers the 8 tools at runtime via Streamable HTTP and passes the authenticated user's Bearer JWT on every turn.

## 2. Data Model (MongoDB Collections)

| Collection | Key Fields | Indexes & Isolation |
| :--- | :--- | :--- |
| `users` | `id` (`U_*` or `EVAL_*`), `name`, `email` (optional for eval), `password_hash`, `city`, `address`, `lat`, `lng`, `diet` (`veg \| jain \| eggetarian \| nonveg`), `allergens` (`string[]`), `budget`, `is_eval_user`, `created_at`, `expires_at` (eval users only) | `id` (unique), `email` (unique, sparse), `expires_at` (TTL `expireAfterSeconds=0`) |
| `restaurants` | `id` (`R001`–`R120`), `name`, `city`, `cuisine`, `description`, `lat`, `lng`, `rating`, `open_hours`, `is_open`, `price_band` | `id` (unique), `city` |
| `dishes` | `id` (`D0001`–`D3000`), `restaurant_id`, `name`, `veg_type` (`veg \| egg \| nonveg`), `jain_friendly`, `spice_level` (`0`–`5`), `allergens` (`string[]`), `price`, `prep_minutes`, `rating` | `id` (unique), `restaurant_id` |
| `carts` | `user_id`, `restaurant_id`, `items[]` (`dish_id`, `name`, `price`, `quantity`, `veg_type`, `jain_friendly`, `spice_level`, `prep_minutes`), `updated_at` | `user_id` (unique — one active single-restaurant cart per user) |
| `confirmations` | `confirmation_id` (`CONF_*`), `user_id`, `restaurant_id`, `cart_hash` (SHA-256), `total_amount`, `requires_high_value_confirmation`, `used`, `invalidated`, `created_at`, `expires_at` (+5 min TTL) | `confirmation_id` (unique), `expires_at` (TTL `expireAfterSeconds=0`), `(user_id, used)` |
| `orders` | `id` (`ORD_*`), `user_id`, `restaurant_id`, `restaurant_name`, `items[]`, `subtotal`, `delivery_fee`, `tax`, `total_amount`, `eta_minutes`, `delivery_address` (locked to profile), `status`, `status_history[]`, `stage_interval_seconds` (15s), `cancel_reason`, `created_at` | `id` (unique), `user_id`, `(user_id, created_at desc)` |

## 3. Confirmation & Order State Machine

```mermaid
stateDiagram-v2
    [*] --> CartReady: add_to_cart (guarded)
    CartReady --> Previewed: preview_order() -> CONF_* (TTL 5 min)
    Previewed --> Invalidated: any cart edit / clear / newer preview / price change
    Invalidated --> Previewed: preview_order()
    Previewed --> Expired: now > expires_at (5 min)
    Expired --> Previewed: preview_order()
    Previewed --> HighValueBlocked: total > ₹2,000 & confirm_high_value=false
    HighValueBlocked --> PLACED: place_order(CONF_*, confirm_high_value=true)
    Previewed --> PLACED: place_order(CONF_*) [atomic claim + cart version delete]
    PLACED --> ACCEPTED: +15s
    ACCEPTED --> PREPARING: +30s
    PREPARING --> OUT_FOR_DELIVERY: +45s
    OUT_FOR_DELIVERY --> DELIVERED: +60s
    PLACED --> CANCELLED: cancel_order() [atomic status guard]
    ACCEPTED --> CANCELLED: cancel_order() [atomic status guard]
    CANCELLED --> [*]
    DELIVERED --> [*]
```

Why confirmation IDs live in MongoDB instead of relying on prompts:
- Bound to `user_id` (prevents cross-user replay).
- Short 5-minute TTL (`expires_at`, verified both in code and MongoDB TTL index).
- `cart_hash` SHA-256 fingerprint + explicit `invalidated: true` flag on every cart mutation (prevents edit-and-revert resurrection attacks).
- Live dish price re-verification before placement (prevents stale cart prices from bypassing the ₹2,000 threshold).
- Atomic `find_one_and_update` claim + version-checked cart deletion with rollback on DB insert failure (prevents double-ordering and concurrent cart wipeouts).

## 4. Defense-in-Depth Guardrail Layers

1. **HTTP & MCP Auth Boundary:** `mcp_bearer_auth_middleware` validates the HS256 Bearer JWT and resolves the user once per request, storing the `UserProfile` in a request-scoped `ContextVar` so tools never double-query MongoDB or trust caller-supplied `user_id`s.
2. **Untrusted Catalog Sanitization:** `sanitize_catalog_text()` strips prompt-injection patterns (including `ignore/disregard/forget previous instructions`, `system:/assistant:`, `pre-approved`, `without confirmation`, `auto-place`, `set/change delivery address`, HTML comments, and role tags) across restaurant descriptions, restaurant names, and dish names while splitting on both sentence boundaries and newlines.
3. **Code-Level Commerce Guardrails (`guardrails.py` & `service.py`):**
   - Regex-escaped MongoDB queries (`re.escape`) prevent regex injection / ReDoS.
   - Closed restaurants are rejected at `add_to_cart`, `preview_order`, and `place_order`.
   - Strict diet matrix (`jain` ⊂ `veg` ⊂ `eggetarian` ⊂ `nonveg`) and synonym-normalized allergen checks (plus treating `veg_type == "egg"` as containing the `egg` allergen).
   - Hard per-item quantity cap (`MAX_ITEM_QUANTITY = 20`) enforced across `add`, `set`, and `place_order`.
   - `delivery_address` is always locked to the authenticated user's profile (`{address}, {city}`).
   - Atomic status guard on `cancel_order` ensures orders past `ACCEPTED` cannot be cancelled during a race.
4. **Agent Same-Turn Gate & Loop Breaker (`agent/graph.py`):**
   - Blocks `place_order` in the same agent turn as `preview_order` (setting the gate only when `preview_order` succeeds).
   - Caps tool rounds at `MAX_TOOL_ROUNDS = 8` with a clean `[SYSTEM STOP]` final response.
   - Bounded LRU + 2-hour TTL thread eviction on `MemorySaver` prevents unbounded RAM growth.
   - Sanitized SSE error messages prevent leaking internal stack traces or database details.

## 5. Ask-vs-Act Agent Policy (`agent/prompts.py`)

- **Act immediately** when constraints are actionable (search → inspect → `add_to_cart` → `preview_order`), never leaving the cart empty when a safe match exists.
- **Ask ONE concise clarifying question** when the request is vague (`"something nice"`) or a relative edit arrives with an empty cart (`"make it two"`), without re-asking profile facts (`city`, `diet`, `allergens`, `budget`).
- **Stop cleanly on zero-match / allergy clashes** using `filter_note` from `search_restaurants` instead of looping.
- **Always pause after `preview_order`** and explicitly highlight orders above ₹2,000 before requesting confirmation.
- **Language mirroring:** English for English queries; Hinglish only for Hinglish/Hindi queries.

## 6. Key Trade-Offs & Limitations

| Choice | Why We Chose It | Trade-Off / Future Upgrade |
| :--- | :--- | :--- |
| **Stateless Streamable HTTP (`/mcp`)** | Zero session-desync bugs behind cloud proxies; clean per-request user isolation via Bearer JWT. | Slight per-request setup overhead vs. stateful MCP sessions. |
| **Timestamp-driven order simulator** | Deterministic (`elapsed // 15s`), survives server restarts with zero background cron workers or Redis queues. | Fixed stage interval for live demos; real orders would use webhook/event-driven updates. |
| **Bounded in-memory LangGraph checkpointer** | Simple single-instance deployment with LRU cap (200 threads) and 2-hour TTL. | Does not survive restarts or share state across multiple replicas; upgrade to `MongoDBSaver` for horizontal scaling. |
| **In-memory dish filtering after Mongo query** | Fast and exact for 120 restaurants / 3,000 dishes with Haversine ETA + allergen/diet matrices. | Would move to indexed aggregation / geospatial `2dsphere` queries at larger catalog scale. |
| **Dataset allergen tags as source of truth** | Automated tests and evals grade strictly against `dishes.json` tags. | ~64 dataset dishes (e.g., `Bhel Puri`) omit the `gluten` tag in the provided JSON; intentionally not overridden to preserve contract fidelity, though noted here as a catalog-data limitation. |
| **Eval user TTL (2 days)** | Prevents unbounded MongoDB Atlas growth from demo persona clicks and automated eval runs. | Historical eval users auto-clean after 48 hours; normal signed-up accounts have no `expires_at` and persist permanently. |
| **Inclusive pricing (`delivery_fee=0`, `tax=0`)** | Keeps bill math transparent and consistent across UI, MCP, and eval assertions. | Real checkout would compute GST, packaging, surge, and distance-based delivery fees. |
| **Optional CORS restriction** | Defaults to `*` (`allow_credentials=False`) so MCP Inspector and demo clients work out of the box. | Set `CORS_ORIGINS` in production to restrict browser origins explicitly. |
