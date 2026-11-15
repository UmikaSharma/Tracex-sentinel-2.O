
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from sqlalchemy import text

from database.connection import engine
from database.models import Base
from backend.api.transactions import router as transactions_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Startup sequence:
    1. Auto-create database tables (transactions, alerts) if missing.
    2. Safely load the champion LightGBM AML scoring model into app state.
    """
    print("TraceX Sentinel: Starting up...")
    try:
        Base.metadata.create_all(bind=engine)
        print("TraceX Sentinel: Database tables verified.")
    except Exception as e:
        print(f"TraceX Sentinel WARNING: Database table verification error: {e}")

    try:
        from backend.services.aml_scorer import AMLScoringService
        app.state.aml_scorer = AMLScoringService()
        print("TraceX Sentinel: AML Scoring Service initialized.")
    except Exception as e:
        print(f"TraceX Sentinel WARNING: Could not load AML Scoring Service: {e}")
        app.state.aml_scorer = None

    yield
    print("TraceX Sentinel: Shutting down.")


app = FastAPI(
    title="TraceX Sentinel API",
    description="AML Transaction Monitoring and Investigation System",
    version="2.0.0",
    lifespan=lifespan,
)

# ─── Routers ──────────────────────────────────────────────────────────────────
app.include_router(transactions_router)


# ─── Core endpoints ───────────────────────────────────────────────────────────
@app.get("/", tags=["Health"])
def root():
    return {
        "message": "Welcome to TraceX Sentinel API",
        "status": "running",
        "docs": "/docs",
    }


@app.get("/health", tags=["Health"])
def health_check():
    return {
        "status": "healthy",
        "application": "TraceX Sentinel",
        "version": "2.0.0",
    }


@app.get("/health/database", tags=["Health"])
def database_health():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return {
            "status": "connected",
            "database": "tracex_sentinel",
        }

    except Exception:
        raise HTTPException(
            status_code=503,
            detail="Database connection unavailable",
        )
