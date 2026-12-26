from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.auth.router import router as auth_router
from app.auth.service import AuthError, verify_token_and_get_user
from app.commerce.router import router as commerce_router
from app.config import settings
from app.db import close_db, connect_db, get_db
from app.mcp_server.server import current_mcp_user, mcp_http_app
from app.agent.router import router as agent_router


@asynccontextmanager
async def app_lifespan(app: FastAPI):
    await connect_db()
    async with mcp_http_app.lifespan(app):
        yield
    await close_db()


app = FastAPI(title="Twiggy Commerce & Genie API", lifespan=app_lifespan)

# CORS configured for React frontend, MCP Inspector, and deployed clients using Bearer tokens
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.resolved_cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Mcp-Session-Id"],
)


@app.middleware("http")
async def mcp_bearer_auth_middleware(request: Request, call_next):
    """Enforce per-user Bearer JWT authentication at the HTTP boundary for /mcp."""
    if request.url.path.rstrip("/") == "/mcp" and request.method != "OPTIONS":
        auth_header = request.headers.get("authorization", "")
        if not auth_header.lower().startswith("bearer "):
            return JSONResponse(
                status_code=401,
                content={
                    "error": "UNAUTHORIZED",
                    "message": "Missing Authorization: Bearer <token> header for /mcp.",
                },
            )
        token = auth_header[7:].strip()
        try:
            user = await verify_token_and_get_user(token)
        except AuthError as e:
            return JSONResponse(
                status_code=e.status_code,
                content={"error": "UNAUTHORIZED", "message": e.message},
            )
        ctx_token = current_mcp_user.set(user)
        try:
            return await call_next(request)
        finally:
            current_mcp_user.reset(ctx_token)
    return await call_next(request)


app.include_router(auth_router)
app.include_router(commerce_router)
app.include_router(agent_router)


@app.get("/health")
async def health():
    db = get_db()
    collections = await db.list_collection_names()
    return {"status": "ok", "collections": collections}


# Mount LAST so /health and /api/* match first, and POST /mcp resolves directly with zero redirects
app.mount("/", mcp_http_app)