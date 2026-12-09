"""Authenticated FastAPI endpoints for the React travel-planner dashboard."""

from __future__ import annotations

import json
import logging
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

import requests
from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.httpsredirect import HTTPSRedirectMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator

from config import Config
from database.db import (
    DatabaseError,
    claim_unassigned_legacy_plans,
    count_unassigned_legacy_plans,
    create_user,
    delete_user_history,
    get_travel_plan_by_id,
    get_user_by_email,
    init_db,
    list_travel_plans,
    list_users,
    save_travel_plan,
    update_travel_plan_map,
)
from orchestrator.graph import generate_travel_plan
from orchestrator.state import TravelRequest
from security.auth import (
    Principal,
    authenticate,
    current_principal,
    hash_password,
    issue_session,
    refresh_csrf_token,
    require_admin,
    revoke_session,
)
from security.crypto import (
    EncryptedDataError,
    EncryptionConfigurationError,
    encrypt_json,
    validate_encryption_key,
)
from security.prompt_guard import validate_user_text
from services.map_service import build_map_data
from services.travel_service import LLMServiceError
from utils.pdf_generator import generate_travel_plan_pdf

logger = logging.getLogger(__name__)
CONSENT_VERSION = "travel-plan-storage-v1"


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize local persistence before serving requests."""
    if Config.APP_ENV == "production" and not Config.SECURE_COOKIES:
        raise RuntimeError("SECURE_COOKIES must be enabled in production.")
    validate_encryption_key()
    init_db()
    yield


app = FastAPI(
    title="VoyageAI Travel Planner API",
    description="Authenticated API for the VoyageAI React dashboard and LangGraph agents.",
    version="1.1.0",
    lifespan=lifespan,
)
if Config.FORCE_HTTPS:
    app.add_middleware(HTTPSRedirectMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(Config.CORS_ORIGINS),
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token"],
)


@app.exception_handler(RequestValidationError)
async def sanitized_validation_error(
    _: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """Return validation messages without echoing potentially sensitive inputs."""
    details = [
        {
            "loc": error.get("loc", ()),
            "msg": error.get("msg", "Invalid request."),
            "type": error.get("type", "value_error"),
        }
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={"detail": details},
    )


@app.middleware("http")
async def apply_security_headers_and_check_origin(request: Request, call_next):
    """Apply browser security headers and enforce mutation origins."""
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        origin = request.headers.get("origin")
        allowed_origins = set(Config.CORS_ORIGINS)
        allowed_origins.add(str(request.base_url).rstrip("/"))
        if origin:
            if origin.rstrip("/") not in allowed_origins:
                return Response(
                    content='{"detail":"Request origin is not allowed."}',
                    status_code=status.HTTP_403_FORBIDDEN,
                    media_type="application/json",
                )
        elif Config.APP_ENV == "production":
            return Response(
                content='{"detail":"A valid request origin is required."}',
                status_code=status.HTTP_403_FORBIDDEN,
                media_type="application/json",
            )

    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    if Config.APP_ENV == "production" and request.url.scheme == "https":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=6, max_length=254)
    password: str = Field(min_length=12, max_length=72)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        email = value.strip().lower()
        if not re.fullmatch(r"[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,63}", email):
            raise ValueError("Enter a valid email address.")
        return email

    @field_validator("password")
    @classmethod
    def validate_password_bytes(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password must be at most 72 UTF-8 bytes.")
        return value


class LoginRequest(RegisterRequest):
    password: str = Field(min_length=1, max_length=72)


class PlanCreateRequest(TravelRequest):
    model_config = ConfigDict(extra="forbid")

    consent_to_storage: bool = False


class MapRequest(BaseModel):
    """Request to refresh provider-verified markers for a saved plan."""

    model_config = ConfigDict(extra="forbid")
    refresh: bool = False


class MapPreviewRequest(BaseModel):
    """Minimal travel data needed for a user-requested, non-persisted map lookup."""

    model_config = ConfigDict(extra="forbid")
    starting_location: str = Field(min_length=2, max_length=120)
    destination: str = Field(min_length=2, max_length=150)
    region_or_country: str = Field(default="", max_length=100)
    attractions: list[str] = Field(default_factory=list, max_length=30)

    @field_validator("starting_location", "destination", "region_or_country")
    @classmethod
    def clean_map_location(cls, value: str, info) -> str:
        if not value.strip() and info.field_name == "region_or_country":
            return ""
        return validate_user_text(value, "Map location")

    @field_validator("attractions")
    @classmethod
    def clean_attraction_names(cls, values: list[str]) -> list[str]:
        if any(len(value) > 160 for value in values):
            raise ValueError("Map location is too long.")
        return [validate_user_text(value, "Map location") for value in values]


class DeleteHistoryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmation: Literal[True]


class PlanPdfRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan: dict[str, Any] = Field(min_length=1)

    @field_validator("plan")
    @classmethod
    def bound_plan_size(cls, value: dict[str, Any]) -> dict[str, Any]:
        if len(json.dumps(value, ensure_ascii=True, default=str)) > 250_000:
            raise ValueError("Travel plan is too large to export.")
        return value


class HealthResponse(BaseModel):
    """Safe service status metadata."""

    status: str
    app_name: str
    llm_configured: bool
    llm_provider: str | None
    llm_model: str | None
    hotel_listings_configured: bool
    map_provider: str


def _plan_filename(plan: dict[str, Any]) -> str:
    destination = str(
        plan.get("destination", {}).get("primary_destination", "travel-plan")
    ).lower()
    slug = re.sub(r"[^a-z0-9]+", "-", destination).strip("-")[:60] or "travel-plan"
    return f'attachment; filename="voyageai-{slug}.pdf"'


def _require_encryption_ready() -> None:
    try:
        encrypt_json({})
    except EncryptionConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Secure plan storage is not configured.",
        ) from exc


@app.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Return safe backend status without exposing secret values."""
    provider = Config.get_provider_status()
    return HealthResponse(
        status="ok",
        app_name=Config.APP_NAME,
        llm_configured=provider["configured"],
        llm_provider=provider["active_provider"],
        llm_model=provider["active_model"],
        hotel_listings_configured=bool(Config.GOOGLE_MAPS_API_KEY),
        map_provider=provider["map_provider"],
    )


@app.post("/api/auth/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, response: Response) -> dict[str, Any]:
    """Create a user account; admin privilege is granted only by server allowlist."""
    if get_user_by_email(payload.email) is not None:
        raise HTTPException(status_code=409, detail="Unable to create this account.")
    role = "admin" if payload.email in Config.ADMIN_EMAILS else "user"
    try:
        user_id = create_user(payload.email, hash_password(payload.password), role)
    except DatabaseError:
        logger.warning("Account registration failed due to a database constraint.")
        raise HTTPException(status_code=409, detail="Unable to create this account.") from None
    return issue_session(response, user_id)


@app.post("/api/auth/login")
def login(payload: LoginRequest, response: Response) -> dict[str, Any]:
    """Verify credentials and issue an opaque, server-side session cookie."""
    user = authenticate(payload.email, payload.password)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    return issue_session(response, int(user["id"]))


@app.get("/api/auth/me")
def auth_me(principal: Principal = Depends(current_principal)) -> dict[str, Any]:
    """Return the signed-in user's safe profile and a rotated CSRF token."""
    return {
        "user": {
            "id": principal.user_id,
            "email": principal.email,
            "role": principal.role,
        },
        "csrf_token": refresh_csrf_token(principal),
    }


@app.post("/api/auth/logout")
def logout(
    response: Response,
    principal: Principal = Depends(current_principal),
) -> dict[str, str]:
    """Revoke the current session and clear its HttpOnly cookie."""
    revoke_session(principal, response)
    return {"status": "ok"}


@app.get("/api/admin/users")
def admin_users(_: Principal = Depends(require_admin)) -> list[dict[str, Any]]:
    """List non-secret account metadata for administrators."""
    return list_users()


@app.get("/api/admin/legacy-history")
def admin_legacy_history(_: Principal = Depends(require_admin)) -> dict[str, int]:
    """Show only the count of encrypted legacy plans without an owner."""
    return {"unassigned_count": count_unassigned_legacy_plans()}


@app.post("/api/admin/legacy-history/claim")
def claim_legacy_history(
    payload: DeleteHistoryRequest,
    principal: Principal = Depends(require_admin),
) -> dict[str, int]:
    """Let an administrator explicitly adopt migrated, ownerless legacy history."""
    if not payload.confirmation:
        raise HTTPException(status_code=400, detail="Explicit confirmation is required.")
    claimed = claim_unassigned_legacy_plans(principal.user_id)
    return {"claimed": claimed}


@app.get("/api/plans")
def plans(principal: Principal = Depends(current_principal)) -> list[dict[str, Any]]:
    """List only the authenticated user's consented, encrypted travel plans."""
    return list_travel_plans(principal.user_id, limit=50)


@app.post("/api/plans", status_code=status.HTTP_201_CREATED)
def create_plan(
    payload: PlanCreateRequest,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    """Generate an in-memory plan and persist it only with explicit consent."""
    if payload.consent_to_storage:
        _require_encryption_ready()
    request_data = payload.model_dump(exclude={"consent_to_storage"})
    try:
        plan = generate_travel_plan(TravelRequest.model_validate(request_data))
        if payload.consent_to_storage:
            plan_id = save_travel_plan(
                plan,
                owner_user_id=principal.user_id,
                consent_version=CONSENT_VERSION,
            )
            plan["id"] = plan_id
        else:
            plan["id"] = None
        return plan
    except (LLMServiceError, DatabaseError, EncryptedDataError, ValueError, RuntimeError) as exc:
        logger.error("Travel plan generation failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Travel plan generation failed. Please retry.",
        ) from None


@app.get("/api/plans/{plan_id}")
def plan_by_id(
    plan_id: int,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    """Return a saved plan only when it belongs to the authenticated user."""
    plan = get_travel_plan_by_id(plan_id, principal.user_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="Travel plan not found.")
    return plan


@app.get("/api/plans/{plan_id}/pdf")
def plan_pdf(
    plan_id: int,
    principal: Principal = Depends(current_principal),
) -> Response:
    """Generate a PDF only for a saved plan owned by the requester."""
    plan = get_travel_plan_by_id(plan_id, principal.user_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="Travel plan not found.")
    return Response(
        content=generate_travel_plan_pdf(plan),
        media_type="application/pdf",
        headers={"Content-Disposition": _plan_filename(plan)},
    )


@app.post("/api/plans/pdf")
def ephemeral_plan_pdf(
    payload: PlanPdfRequest,
    _: Principal = Depends(current_principal),
) -> Response:
    """Export a non-persisted plan without writing it to the database."""
    return Response(
        content=generate_travel_plan_pdf(payload.plan),
        media_type="application/pdf",
        headers={"Content-Disposition": _plan_filename(payload.plan)},
    )


@app.post("/api/plans/{plan_id}/map")
def plan_map(
    plan_id: int,
    request: MapRequest | None = None,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    """Add provider-verified map data to a saved plan owned by the requester."""
    plan = get_travel_plan_by_id(plan_id, principal.user_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="Travel plan not found.")
    current_map = plan.get("map_data", {})
    if current_map.get("status") == "ok" and not (request and request.refresh):
        return current_map

    try:
        map_data = build_map_data(
            plan["request"]["starting_location"],
            plan["destination"]["primary_destination"],
            plan["destination"]["region_or_country"],
            plan["destination"]["attractions"],
        )
        update_travel_plan_map(plan_id, principal.user_id, map_data)
        return map_data
    except (requests.RequestException, ValueError, DatabaseError, RuntimeError) as exc:
        logger.error("Map lookup failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Map lookup failed. Please retry.",
        ) from None


@app.post("/api/maps/preview")
def map_preview(
    payload: MapPreviewRequest,
    _: Principal = Depends(current_principal),
) -> dict[str, Any]:
    """Resolve map locations on request without persisting an unconsented plan."""
    attractions = [{"name": name} for name in payload.attractions]
    try:
        return build_map_data(
            payload.starting_location,
            payload.destination,
            payload.region_or_country,
            attractions,
        )
    except (requests.RequestException, ValueError, RuntimeError) as exc:
        logger.error("Map preview failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Map lookup failed. Please retry.",
        ) from None


@app.delete("/api/me/history")
def delete_history(
    payload: DeleteHistoryRequest,
    principal: Principal = Depends(current_principal),
) -> dict[str, int]:
    """Delete the authenticated user's history after explicit confirmation."""
    if not payload.confirmation:
        raise HTTPException(status_code=400, detail="Explicit confirmation is required.")
    return {"deleted": delete_user_history(principal.user_id)}


_frontend_dist = Path(__file__).resolve().parent / "frontend" / "dist"
if _frontend_dist.is_dir():
    app.mount("/", StaticFiles(directory=_frontend_dist, html=True), name="frontend")
