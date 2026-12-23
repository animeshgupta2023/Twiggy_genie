from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.db import connect_db, close_db, get_db
from app.auth.router import router as auth_router
from app.commerce.router import router as commerce_router

@asynccontextmanager
async def app_lifespan(app: FastAPI):
    await connect_db()
    yield
    await close_db()


app = FastAPI(title="Twiggy Commerce & Genie API", lifespan=app_lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],  # React Vite dev server
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(commerce_router)

@app.get("/health")
async def health():
    db = get_db()
    collections = await db.list_collection_names()
    return {"status": "ok", "collections": collections}