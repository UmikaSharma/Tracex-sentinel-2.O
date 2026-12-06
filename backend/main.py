
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from database.connection import SessionLocal, engine
from database.models import Base
from backend.api.transactions import router as transactions_router
from backend.api.auth import router as auth_router
from backend.api.deps import get_current_active_user
from backend.services.auth_service import AuthService


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Startup sequence:
    1. Auto-create database tables (transactions, alerts, users, sessions, otp, audit) if missing.
    2. Seed default administrative credentials for initial system access.
    3. Safely load the champion LightGBM AML scoring model into app state.
    """
    print("TraceX Sentinel: Starting up...")
    try:
        Base.metadata.create_all(bind=engine)
        print("TraceX Sentinel: Database tables verified.")
    except Exception as e:
        print(f"TraceX Sentinel WARNING: Database table verification error: {e}")

    try:
        with SessionLocal() as db:
            AuthService.seed_initial_admin(db)
    except Exception as e:
        print(f"TraceX Sentinel WARNING: Could not seed admin account: {e}")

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

# ─── CORS Middleware ──────────────────────────────────────────────────────────
# Enables seamless communication between React frontend and FastAPI backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8501",
        "http://127.0.0.1:8501",
    ],
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Routers ──────────────────────────────────────────────────────────────────
# Public / 2FA Challenge & Session Endpoints
app.include_router(auth_router)

# Protected AML Operational & Scoring Endpoints (Enforces active authenticated session)
app.include_router(
    transactions_router,
    dependencies=[Depends(get_current_active_user)],
)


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
