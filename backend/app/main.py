from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
from app.core.database import Base, engine, SessionLocal
from contextlib import asynccontextmanager
# Import models to register them with Base
from app.models import conversation, document, demo
from app.core.demo import DemoSessionMiddleware

# Create tables
Base.metadata.create_all(bind=engine)

from app.api.api import api_router
from app.services.regeneration import recover_interrupted_regenerations


@asynccontextmanager
async def lifespan(app):
    # Current deployment has one backend process. Recover only its abandoned attempts.
    with SessionLocal() as session:
        recover_interrupted_regenerations(session)
    yield

app = FastAPI(
    title="RAG Knowledge Base API",
    description="API for RAG Knowledge Base System",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(api_router, prefix="/api/v1")
app.add_middleware(DemoSessionMiddleware)

# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, replace with specific origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def root():
    return {"message": "Welcome to RAG Knowledge Base API"}

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
