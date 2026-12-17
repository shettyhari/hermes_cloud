from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import (
    routes_agent,
    routes_agents,
    routes_auth,
    routes_chat,
    routes_conversations,
    routes_integrations,
    routes_memory,
    routes_monitoring,
    routes_settings,
    routes_skills,
    routes_webhooks,
)
from app.core.bootstrap import bootstrap_database
from app.core.config import get_settings
from app.core.database import Base, engine

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Several uvicorn workers start at once: serialize schema creation and seeding with a
    # PostgreSQL advisory lock, or two workers race to create the same new table.
    async with engine.begin() as conn:
        if conn.dialect.name == "postgresql":
            await conn.execute(text("SELECT pg_advisory_xact_lock(726354981)"))
        await conn.run_sync(Base.metadata.create_all)
        async with AsyncSession(bind=conn, expire_on_commit=False) as db:
            await bootstrap_database(db)
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(routes_monitoring.router)
app.include_router(routes_auth.router)
app.include_router(routes_chat.router)
app.include_router(routes_agent.router)
app.include_router(routes_agents.router)
app.include_router(routes_skills.router)
app.include_router(routes_memory.router)
app.include_router(routes_conversations.router)
app.include_router(routes_integrations.router)
app.include_router(routes_settings.router)
app.include_router(routes_webhooks.router)
