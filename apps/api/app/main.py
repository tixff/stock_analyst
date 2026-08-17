from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.db import init_db_schema
from app.ingest.universe import warm_universe_async
from app.routes import router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await init_db_schema()
    warm_universe_async()
    yield


app = FastAPI(title="stock_analyst API", version="0.1.0", lifespan=lifespan)
_settings = get_settings()
_cors_origins = [o.strip() for o in _settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins or ["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router)
