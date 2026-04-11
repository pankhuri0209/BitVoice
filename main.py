import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from database import Base, engine
from routes import auth, callbacks, incoming_call, menu, registration

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield


app = FastAPI(title="BitVoice — Bitcoin by Phone", lifespan=lifespan)

app.include_router(incoming_call.router, prefix="/voice")
app.include_router(auth.router, prefix="/voice")
app.include_router(registration.router, prefix="/voice")
app.include_router(menu.router, prefix="/voice")
app.include_router(callbacks.router, prefix="/voice")


@app.get("/health")
async def health():
    return {"status": "ok", "service": "BitVoice"}
