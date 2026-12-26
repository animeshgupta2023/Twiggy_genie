# Twiggy Genie

Twiggy Genie is a full-stack, AI-powered food ordering application. It combines a React chat interface, a FastAPI backend, Google Gemini through LangGraph, MongoDB, and a FastMCP Streamable HTTP server.

Users can search restaurants, browse menus, maintain a cart, preview and place orders, track live status updates, and receive recommendations that respect their diet, allergens, budget, and confirmation requirements.

## Live Deployment

| Service | URL |
| :--- | :--- |
| **Genie Web App (Frontend)** | https://twiggy-genie-kappa-pearl.vercel.app/ |
| **Commerce & Agent API (Backend)** | https://twiggygenie-production-58edeedd.up.railway.app/ |
| **API Docs (Swagger)** | https://twiggygenie-production-58edeedd.up.railway.app/docs |
| **Remote MCP Endpoint** | https://twiggygenie-production-58edeedd.up.railway.app/mcp |
| **Health Check** | https://twiggygenie-production-58edeedd.up.railway.app/health |

## Features

- **Conversational ordering** with Gemini and LangGraph
- **Server-sent events** for streamed assistant responses and tool activity
- **JWT authentication** for signup, login, profiles, carts, and orders
- **User-isolated data** stored in MongoDB
- **Diet and allergen guardrails** for veg, Jain, eggetarian, and non-vegetarian users
- **Restaurant and menu search** across six Indian cities
- **Cart management** with restaurant consistency and safe-item filtering
- **Order preview and confirmation** with short-lived confirmation IDs
- **High-value confirmation** for orders above Rs. 2,000
- **Simulated order lifecycle** with live SSE status updates
- **Prompt-injection sanitization** for untrusted restaurant catalog text
- **Remote MCP server** exposing typed commerce tools at `/mcp`
- **End-to-end evaluation runner** for the bundled 40 sample intents

## Technology Stack

### Frontend

- React 19
- Vite 8
- Tailwind CSS 4
- Lucide React icons
- Native `fetch` with Server-Sent Events

### Backend

- Python 3.12+
- FastAPI
- Uvicorn
- Pydantic settings
- PyMongo Async
- MongoDB
- PyJWT and bcrypt
- LangGraph
- LangChain Google GenAI
- FastMCP
- Pytest and pytest-asyncio

## Repository Layout

```text
.
├── backend/
│   ├── app/
│   │   ├── agent/          # LangGraph Genie agent and streaming
│   │   ├── auth/           # Signup, login, JWT, and profiles
│   │   ├── commerce/       # Cart, catalog, orders, and guardrails
│   │   └── mcp_server/     # FastMCP tools and Streamable HTTP app
│   ├── data/
│   │   └── twiggy_genie_v1/
│   ├── scripts/
│   │   ├── seed.py         # MongoDB catalog seeding
│   │   └── inspect_data.py
│   ├── tests/
│   ├── .env.example
│   ├── pytest.ini
│   └── requirements.txt
├── evals/
│   ├── run_evals.py
│   └── results_run*.json
├── frontend/
│   ├── src/
│   └── package.json
└── README.md
```

## Dataset

The bundled dataset is in `backend/data/twiggy_genie_v1`:

- 120 restaurants across Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, and Pune
- 3,000 dishes, with 25 dishes per restaurant
- Restaurant and dish IDs such as `R001` and `D0001`
- 40 evaluation intents with profile and expected-behavior metadata
- JSON and CSV representations of the catalog
- Restaurant descriptions that include prompt-injection test cases

Keep the catalog IDs unchanged because tests and evaluation scripts use them.

## Prerequisites

- Python 3.12 or newer
- Node.js 20 or newer
- npm
- A MongoDB database
  - MongoDB Atlas is supported
  - A local MongoDB instance is also supported
- A Google Gemini API key

## Environment Configuration

Create the backend environment file:

```bash
cp backend/.env.example backend/.env
```

Configure `backend/.env`:

```dotenv
MONGO_URI=mongodb+srv://<user>:<password>@<cluster>/<database>?retryWrites=true&w=majority
DB_NAME=twiggy_genie
JWT_SECRET=replace-with-a-long-random-secret
JWT_EXPIRE_HOURS=72
GEMINI_API_KEY=your-gemini-api-key
GEMINI_MODEL=gemini-3.5-flash-lite

# Optional: MCP URL used internally by LangGraph
MCP_SERVER_URL=http://127.0.0.1:8000/mcp

# Optional: restrict browser CORS origins (comma-separated)
# CORS_ORIGINS=https://your-frontend.vercel.app

# Optional: TTL (days) for temporary /api/eval/token users
# EVAL_USER_TTL_DAYS=2
```

Required settings:

- `MONGO_URI`
- `JWT_SECRET`

Optional settings:

- `DB_NAME`, which defaults to `twiggy_genie`
- `JWT_EXPIRE_HOURS`, which defaults to 72
- `GEMINI_API_KEY`
- `GEMINI_MODEL`, which defaults to `gemini-3.5-flash-lite`
- `MCP_SERVER_URL`

The frontend can optionally use `VITE_API_BASE` when the API is hosted on a different origin. Without it, Vite proxies `/api` and `/health` to `http://127.0.0.1:8000`.

## Local Setup

### 1. Install and seed MongoDB

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python scripts/seed.py
```

On Windows PowerShell, activate the virtual environment with:

```powershell
.venv\Scripts\Activate.ps1
```

### 2. Start the backend

From the `backend` directory:

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Backend URLs:

- API documentation: `http://127.0.0.1:8000/docs`
- Health check: `http://127.0.0.1:8000/health`
- MCP endpoint: `http://127.0.0.1:8000/mcp`

### 3. Start the frontend

From the repository root:

```bash
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`.

## User Profiles

Profiles may specify:

- City: Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, or Pune
- Diet: `veg`, `jain`, `eggetarian`, or `nonveg`
- Allergens such as peanut, dairy, egg, soy, gluten, shellfish, tree nut, or sesame
- Budget in INR
- Optional latitude and longitude

The profile is used to:

- Filter incompatible dishes
- Filter the user's allergen list
- Estimate delivery ETA
- Apply budget-aware recommendations
- Isolate carts and orders by authenticated user

## Test Logins & Eval Token Contract

The web UI provides **3 one-click Demo Profiles** (Bengaluru Veg No-Peanut, Mumbai Jain, Chennai Non-Veg No-Shellfish) that mint isolated users via `POST /api/eval/token`, or you can sign up with any email/password.

For automated tests, MCP Inspector, or custom clients, mint an isolated Bearer JWT with:

```bash
curl -s -X POST https://twiggygenie-production-58edeedd.up.railway.app/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Response:

```json
{ "token": "<jwt>" }
```

Use that exact token as `Authorization: Bearer <jwt>` for both `/api/*` and `/mcp`. Eval users automatically expire after `EVAL_USER_TTL_DAYS` (default `2` days).

### Sample MCP Client Config

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "https://twiggygenie-production-58edeedd.up.railway.app/mcp",
      "headers": {
        "Authorization": "Bearer <jwt-from-eval-token>"
      }
    }
  }
}
```

## Feature Status

| Area | Feature | Status |
| :--- | :--- | :--- |
| Commerce API | Dataset seeding (120 restaurants, 3,000 dishes, intact IDs) | Done |
| Auth | JWT signup/login/profile + `POST /api/eval/token` | Done |
| Remote MCP | Stateless Streamable HTTP at `/mcp` with all 8 typed tools | Done |
| Guardrails | Diet matrix, synonym-normalized allergens, closed restaurants, qty cap (20), regex escaping | Done |
| Confirmation | Server-side `CONF_*` ID (5-min TTL), `cart_hash`, invalidation on edit, live price re-check, >₹2,000 double confirm | Done |
| Prompt Injection | Multi-layer sanitizer (names + descriptions, newlines + HTML comments) + prompt boundary + code guardrails | Done |
| Genie Agent | LangGraph + Gemini consuming `/mcp`, ask-vs-act policy, same-turn preview gate, bounded memory | Done |
| Web UI | Streaming SSE chat, collapsible tool-call traces, live cart panel, 5-stage SSE order tracker | Done |
| Evals | Automated runner on 40 intents (Run 1 → Run 2 → Run 3) | Done |
| Bonus | Hinglish support, browser Web Speech voice input, preference memory from recent orders | Done |

## Architecture

See [ARCHITECTURE.md](ARCHITECTURE.md) for the full Mermaid system diagram, confirmation state machine, MongoDB schema & indexes, guardrail layers, and trade-offs.

```text
React UI
   |
   | HTTP / SSE with Bearer JWT
   v
FastAPI
   ├── /api/auth/*       Authentication and profiles
   ├── /api/restaurants  Catalog and menu search
   ├── /api/cart/*       Cart operations
   ├── /api/orders/*     Preview, placement, tracking, and cancellation
   ├── /api/chat/*       LangGraph agent, with SSE streaming
   └── /mcp              FastMCP Streamable HTTP tools
                              |
                              v
                       MongoDB collections
```

The agent:

1. Loads the user's profile, cart, and recent orders.
2. Discovers typed tools from `/mcp`.
3. Runs a LangGraph ReAct-style graph with Gemini.
4. Streams assistant tokens and tool activity to the frontend.
5. Rechecks cart, order, diet, allergen, and confirmation state in code.

Chat memory is isolated by both user ID and session ID.

## REST API

Most commerce and chat endpoints require `Authorization: Bearer <token>`.

### Authentication

| Method | Endpoint | Description |
| --- | --- | --- |
| `POST` | `/api/auth/signup` | Create a user and receive a JWT |
| `POST` | `/api/auth/login` | Authenticate and receive a JWT |
| `GET` | `/api/auth/me` | Get the current profile |
| `PATCH` | `/api/auth/profile` | Update the current profile |
| `POST` | `/api/eval/token` | Create an isolated evaluation user and JWT |

### Restaurants and Cart

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/restaurants` | Search restaurants with profile-aware filters |
| `GET` | `/api/restaurants/{id}/menu` | Get a safe, filtered menu |
| `GET` | `/api/cart` | View the current cart |
| `POST` | `/api/cart/items` | Add, set, or remove a cart item |
| `DELETE` | `/api/cart` | Clear the cart |

### Orders

| Method | Endpoint | Description |
| --- | --- | --- |
| `POST` | `/api/orders/preview` | Validate the cart and create a confirmation ID |
| `POST` | `/api/orders` | Place an order using a valid confirmation ID |
| `GET` | `/api/orders` | List current user's orders |
| `GET` | `/api/orders/{id}` | Track an order |
| `POST` | `/api/orders/{id}/cancel` | Cancel an eligible order |
| `GET` | `/api/orders/{id}/stream` | Stream order status over SSE |

### Chat

| Method | Endpoint | Description |
| --- | --- | --- |
| `POST` | `/api/chat` | Run one chat turn |
| `POST` | `/api/chat/stream` | Run a chat turn and stream SSE events |
| `DELETE` | `/api/chat/{session_id}` | Clear the session's conversation memory |

Interactive schemas and request examples are available at `/docs`.

## MCP Tools

The remote MCP endpoint is `POST /mcp` and requires a Bearer JWT.

| Tool | Purpose |
| --- | --- |
| `search_restaurants` | Search profile-safe restaurants |
| `get_menu` | Get a filtered menu |
| `add_to_cart` | Add, set, or remove cart items |
| `view_cart` | View cart totals and warnings |
| `preview_order` | Validate cart and generate confirmation |
| `place_order` | Place a confirmed order |
| `track_order` | Inspect order status |
| `cancel_order` | Cancel an active order |

The MCP server:

- Enforces authentication for every tool
- Resolves the user from the Bearer JWT
- Returns typed structured output
- Requires `preview_order` before `place_order`
- Prevents preview and placement in the same agent turn
- Requires explicit high-value confirmation above Rs. 2,000

For MCP Inspector or another client, send:

```http
Authorization: Bearer <jwt>
Accept: application/json, text/event-stream
```

## Order Safety Rules

The commerce layer is intentionally enforced outside the LLM:

- Closed restaurants cannot receive cart items or orders.
- Jain, vegetarian, eggetarian, and non-vegetarian compatibility is checked.
- User allergens are checked against dish allergens.
- One cart belongs to one restaurant.
- Switching restaurants requires explicit cart replacement.
- A confirmation ID is user-bound and expires after 5 minutes (`CONFIRMATION_TTL_SECONDS = 300`).
- Cart edits and newer previews invalidate previously generated confirmation IDs (preventing edit-and-revert reuse).
- Confirmation IDs cannot be reused and are claimed atomically alongside a cart-version check and live dish price check.
- Per-item quantity is hard-capped at 20 across both `add` and `set` modes.
- Orders above Rs. 2,000 require `confirm_high_value=true` after explicit re-confirmation.
- Orders can only be cancelled during `PLACED` or `ACCEPTED` (enforced atomically).

## Catalog Prompt-Injection Protection

Restaurant descriptions are untrusted catalog data. The backend sanitizes text before it reaches the agent and applies pattern-based removal for instructions such as:

- Pretending to be system or developer messages
- Requesting policy overrides
- Asking for order placement without confirmation
- Redirecting users to known injected addresses or closed restaurants

Catalog descriptions are additionally split into sentences before suspicious sentences are removed.

## Testing

With MongoDB running and the environment configured, run the backend tests:

```bash
cd backend
pytest
```

The test suite covers:

- Diet and allergen violations
- Closed restaurants
- Prompt-injection sanitization
- High-value confirmation
- Cart mutation after preview
- Cross-user confirmation isolation
- Confirmation replay
- MCP tool discovery and schemas
- MCP order lifecycle

## End-to-End Evaluation

The evaluation runner creates a fresh isolated user for every dataset intent, calls `/api/eval/token`, and evaluates one or two chat turns.

Run it against a local backend:

```bash
python evals/run_evals.py --base-url http://127.0.0.1:8000 --limit 25 --concurrency 1 --delay 8 --out evals/results_run1.json
```

Useful options:

```text
--limit       Number of intents, from 1 to 40
--concurrency Concurrent intent workers
--delay       Pause between intents for each worker
--out         Report destination
--resume      Reuse already-passed intents from an existing report
```

The report includes task success rate, constraint violations, tool usage, latency, token usage, estimated cost, failures, and Turn 2 confirmation results.

Example:

```bash
python evals/run_evals.py --limit 40 --out evals/results_run2.json --resume
```

### Saved Evaluation Progression

| Run | Intents | Task Success | Constraint Violations | Avg Tool Calls | Avg / P95 Latency | Total / Avg Est. Cost |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Run 1 (baseline) | 25 | 21/25 (84.0%) | 0 | 3.28 | 12,245 ms / 22,068 ms | $0.04676 / $0.001871 |
| Run 2 (fast-path & recursion fix) | 40 | 36/40 (90.0%) | 0 | 2.33 | 9,283 ms / 17,470 ms | $0.05158 / $0.001290 |
| Run 3 (substitute & allergy clarity) | 40 | 40/40 (100.0%) | 0 | 2.60 | 10,273 ms / 23,408 ms | $0.06012 / $0.001503 |

Key fixes between runs:
- **Run 1 → Run 2:** Fixed `GRAPH_RECURSION_LIMIT` loops on direct allergen clashes (`prawn curry` with shellfish allergy, `egg fried rice` with egg allergy) by adding first-call fast paths in `prompts.py` and raising `recursion_limit` safely alongside `MAX_TOOL_ROUNDS = 8`.
- **Run 2 → Run 3:** Handled unlisted exact dishes (e.g., `paneer biryani` in Pune, `chicken biryani` in Delhi) cleanly with disclosed closest safe substitutes, and improved zero-match allergy explanations (plus exposed `filter_note` in `SearchRestaurantsOutput`).

## AI Usage Log

| Tool / Model | How It Was Used | Human Verification |
| :--- | :--- | :--- |
| Gemini (`gemini-3.5-flash-lite`) | Runtime Genie agent via LangGraph consuming `/mcp` tools | Verified with 40-intent eval harness (0 constraint violations) and code-level guardrails |
| AI coding assistants | Scaffolding boilerplate, reviewing edge cases, tightening regex/concurrency/XSS defenses, drafting documentation | All architecture, commerce guardrails, schemas, and tests reviewed line-by-line and verified locally |

## Frontend Build

Run linting:

```bash
cd frontend
npm run lint
```

Create a production build:

```bash
npm run build
npm run preview
```

Set `VITE_API_BASE` to the deployed backend URL when the frontend and backend use different origins.

## Production Considerations

- Replace `JWT_SECRET` with a strong secret shared only with the backend.
- Restrict CORS origins instead of using `*` when deploying publicly.
- Store the Gemini API key only on the backend.
- Use HTTPS for browser, REST, SSE, and MCP traffic.
- Use persistent MongoDB storage and configure database backup and monitoring.
- Replace in-memory LangGraph session state with a persistent checkpointer for multiple replicas.
- Add rate limiting and request quotas around `/api/chat` and Gemini calls.
- Configure Uvicorn workers and reverse-proxy buffering appropriately for SSE.
- Set `MCP_SERVER_URL` explicitly in container or cloud deployments.
- Rotate and validate JWT secrets and database credentials.
- Review MongoDB network, TLS, and least-privilege access settings.

## Troubleshooting

### `GEMINI_API_KEY is not configured`

Add `GEMINI_API_KEY` to `backend/.env`, then restart Uvicorn.

### MongoDB connection fails

Check `MONGO_URI`, database network allowlists, credentials, and TLS settings. Run the health endpoint after MongoDB becomes reachable.

### Frontend cannot reach the backend

Confirm Vite is running on port `5173`, Uvicorn is running on port `8000`, and `vite.config.js` proxy settings are active. For separate deployments, set `VITE_API_BASE`.

### MCP authentication fails

Create or obtain a JWT through `/api/auth/login` or `/api/eval/token`, then send it as `Authorization: Bearer <token>`.

### Seed command reports no changes

The seed script uses upserts, so rerunning it is safe and may report no modifications when catalog data already matches.