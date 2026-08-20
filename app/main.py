from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.routers.sessions import router as sessions_router
from app.db.database import Base, engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    # No separate migration tool for this scope — tables are created directly
    # from the SQLAlchemy models on startup. See README.
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="Chat Sessions API", version="0.1.0", lifespan=lifespan)

app.include_router(sessions_router)


@app.exception_handler(RequestValidationError)
def validation_exception_handler(request, exc):
    return JSONResponse(status_code=400, content={"detail": exc.errors()})


@app.get("/health")
def health():
    return {"status": "ok"}
